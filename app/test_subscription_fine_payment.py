from uuid import uuid4

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.utils import timezone
from transbank.common.integration_type import IntegrationType

from .models import SubscriptionFinePayment, WebpayTransaction
from . import test_subscription_breach_obligations as fixtures


@override_settings(
    SUBSCRIPTION_PENALTY_POLICY=fixtures.POLICY,
    TRANSBANK_INTEGRATION_TYPE=IntegrationType.TEST,
    TRANSBANK_COMMERCE_CODE="fine-fixture-merchant",
    TRANSBANK_API_KEY="fake-fixture-key",
)
class SubscriptionFinePaymentTests(TestCase):
    def setUp(self):
        fixtures.SubscriptionBreachObligationTests.setUp(self)
        self.resolution, _ = self.register()

    make_report = fixtures.SubscriptionBreachObligationTests.make_report
    register = fixtures.SubscriptionBreachObligationTests.register

    def attempt(self, **changes):
        values = dict(
            resolution=self.resolution,
            payer=self.producer.user,
            amount_clp=self.resolution.fine_amount_clp,
            payment_environment=self.payment.payment_environment,
            payment_merchant_fingerprint=self.payment.payment_merchant_fingerprint,
            buy_order=uuid4().hex[:24],
            session_id=uuid4().hex,
        )
        values.update(changes)
        return SubscriptionFinePayment(**values)

    def create_attempt(self, **changes):
        row = self.attempt(**changes)
        row.save(force_insert=True)
        return row

    def assert_db_rejected(self, **changes):
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.create_attempt(**changes)

    def test_independent_attempt_no_purchase_or_confirmation(self):
        count = WebpayTransaction.objects.count()
        row = self.attempt()
        row.full_clean()
        row.save(force_insert=True)
        self.resolution.refresh_from_db()
        self.assertEqual(row.status, "STARTING")
        self.assertEqual(self.resolution.fine_status, "PENDING")
        self.assertEqual(self.resolution.refund_status, "PENDING")
        self.assertEqual(WebpayTransaction.objects.count(), count)

    def test_duplicate_active_attempt_rejected(self):
        self.create_attempt()
        self.assert_db_rejected()

    def test_review_required_attempt_blocks_new_attempt(self):
        self.create_attempt(status="REVIEW_REQUIRED")
        self.assert_db_rejected()

    def test_cancelled_attempt_allows_new_record(self):
        self.create_attempt(status="CANCELLED", webpay_token="fake-cancelled-token")
        second = self.create_attempt()
        self.assertEqual(second.status, "STARTING")

    def test_authorized_attempt_blocks_new_attempt(self):
        self.create_attempt(status="AUTHORIZED", webpay_token="fake-authorized-token",
                            provider_authorization_code="fake-code", authorized_at=timezone.now())
        self.assert_db_rejected()

    def test_invalid_amount_rejected(self):
        for amount in (0, 100000000):
            with self.subTest(amount=amount):
                self.assert_db_rejected(amount_clp=amount)

    def test_unknown_origin_rejected(self):
        self.assert_db_rejected(payment_environment="UNKNOWN", payment_merchant_fingerprint="")

    def test_invalid_fingerprint_rejected(self):
        self.assert_db_rejected(payment_merchant_fingerprint="z" * 64)

    def test_pending_requires_token(self):
        self.assert_db_rejected(status="PENDING")
        self.assert_db_rejected(status="PENDING", webpay_token="")

    def test_authorized_requires_evidence(self):
        self.assert_db_rejected(status="AUTHORIZED", webpay_token="fake-token")

    def test_non_authorized_cannot_have_confirmation(self):
        self.assert_db_rejected(authorized_at=timezone.now(), provider_authorization_code="fake-code")

    def test_wrong_payer_amount_and_origin_rejected_by_model_validation(self):
        for changes in (
            {"payer": self.artist.user},
            {"amount_clp": self.resolution.fine_amount_clp + 1},
            {"payment_environment": "LIVE"},
            {"payment_merchant_fingerprint": "b" * 64},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValidationError):
                self.attempt(**changes).full_clean()

    def test_invalid_status_rejected(self):
        self.assert_db_rejected(status="INVALID")
