from datetime import timedelta
from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TransactionTestCase, override_settings
from django.utils import timezone
from transbank.common.integration_type import IntegrationType

from .models import SubscriptionFinePayment
from . import test_subscription_breach_obligations as fixtures
from . import test_subscription_fine_confirmation as confirmation_fixtures
from .subscription_fine_recovery import reconcile_test_fine_payment


@override_settings(
    SUBSCRIPTION_PENALTY_POLICY=fixtures.POLICY,
    SUBSCRIPTION_FINE_PROCESSING_ENABLED=True,
    SUBSCRIPTION_FINE_SDK_TEST_ENABLED=True,
    TRANSBANK_INTEGRATION_TYPE=IntegrationType.TEST,
    TRANSBANK_COMMERCE_CODE="fine-confirm-test",
    TRANSBANK_API_KEY="fake-key",
)
class FineRecoveryTests(TransactionTestCase):
    make_report = fixtures.SubscriptionBreachObligationTests.make_report
    register = fixtures.SubscriptionBreachObligationTests.register
    confirm = confirmation_fixtures.FineConfirmationTests.confirm
    state = confirmation_fixtures.FineConfirmationTests.state

    def setUp(self):
        confirmation_fixtures.FineConfirmationTests.setUp(self)
        patcher = patch("app.subscription_fine_recovery._new_transaction")
        self.query_factory = patcher.start()
        self.addCleanup(patcher.stop)
        self.query = self.query_factory.return_value
        self.query.status.return_value = self.response.copy()

    def age(self):
        SubscriptionFinePayment.objects.filter(pk=self.attempt.pk).update(
            updated_at=timezone.now()-timedelta(minutes=16))

    def recover(self, **changes):
        return reconcile_test_fine_payment(**dict(dict(
            attempt_id=self.attempt.pk, payer_id=self.producer.user_id), **changes))

    def uncertain(self):
        self.gateway.commit.side_effect = TimeoutError()
        self.assertEqual(self.confirm(), "REVIEW_REQUIRED")
        self.age()

    def test_recovers_authorized_without_recommit(self):
        self.uncertain()
        self.assertEqual(self.recover(), "AUTHORIZED")
        self.state("AUTHORIZED", "CONFIRMED")
        self.assertEqual(self.recover(), "AUTHORIZED")
        self.query.status.assert_called_once_with(self.attempt.webpay_token)
        self.query.commit.assert_not_called()
        self.query.create.assert_not_called()
        self.gateway.commit.assert_called_once()

    def test_recent_pending_no_query(self):
        self.assertEqual(self.recover(), "PENDING")
        self.query_factory.assert_not_called()

    def test_old_pending_status_only(self):
        self.age()
        self.assertEqual(self.recover(), "AUTHORIZED")
        self.state("AUTHORIZED", "CONFIRMED")
        self.query.commit.assert_not_called()
        self.gateway.commit.assert_not_called()

    def test_explicit_failure_releases_attempt(self):
        self.uncertain()
        self.query.status.return_value.update(status="FAILED", response_code=-1,
                                              authorization_code="")
        self.assertEqual(self.recover(), "CANCELLED")
        self.state("CANCELLED", "PENDING")
        self.query.commit.assert_not_called()

    def test_failure_wrong_identity_not_released(self):
        self.uncertain()
        self.query.status.return_value.update(status="FAILED", response_code=-1,
                                              authorization_code="", amount=1)
        self.assertEqual(self.recover(), "REVIEW_REQUIRED")
        self.state("REVIEW_REQUIRED", "REVIEW_REQUIRED")

    def test_initialized_not_released(self):
        self.uncertain()
        self.query.status.return_value.update(status="INITIALIZED", response_code=-2,
                                              authorization_code="")
        self.assertEqual(self.recover(), "REVIEW_REQUIRED")
        self.state("REVIEW_REQUIRED", "REVIEW_REQUIRED")

    def test_timeout_and_cooldown(self):
        self.uncertain()
        self.query.status.side_effect = TimeoutError()
        self.assertEqual(self.recover(), "REVIEW_REQUIRED")
        self.assertEqual(self.recover(), "REVIEW_REQUIRED")
        self.query.status.assert_called_once()

    def test_wrong_owner(self):
        self.age()
        with self.assertRaises(ValidationError):
            self.recover(payer_id=self.artist.user_id)
        self.query_factory.assert_not_called()

    def test_live_blocked(self):
        self.age()
        with self.settings(TRANSBANK_INTEGRATION_TYPE=IntegrationType.LIVE):
            with self.assertRaises(ValidationError):
                self.recover()
        self.query_factory.assert_not_called()

    def test_immutable_fields(self):
        for change in (dict(amount_clp=1), dict(payer_id=self.artist.user_id),
                       dict(payment_environment="LIVE"), dict(payment_merchant_fingerprint="a"*64),
                       dict(buy_order="changed"), dict(session_id="changed"),
                       dict(webpay_token="changed"), dict(created_at=timezone.now())):
            with self.subTest(change=change):
                with self.assertRaises(IntegrityError), transaction.atomic():
                    SubscriptionFinePayment.objects.filter(pk=self.attempt.pk).update(**change)
        self.state("PENDING", "PENDING")

    def test_cannot_skip_review(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            SubscriptionFinePayment.objects.filter(pk=self.attempt.pk).update(
                status="AUTHORIZED", provider_authorization_code="FAKE", authorized_at=timezone.now())

    def test_authorized_terminal_evidence_immutable(self):
        self.assertEqual(self.confirm(), "AUTHORIZED")
        for change in (dict(status="REVIEW_REQUIRED", provider_authorization_code="", authorized_at=None),
                       dict(provider_authorization_code="CHANGED")):
            with self.subTest(change=change):
                with self.assertRaises(IntegrityError), transaction.atomic():
                    SubscriptionFinePayment.objects.filter(pk=self.attempt.pk).update(**change)
        self.state("AUTHORIZED", "CONFIRMED")

    def test_pending_attempt_cannot_be_deleted(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            SubscriptionFinePayment.objects.filter(pk=self.attempt.pk).delete()
        self.state("PENDING", "PENDING")

    def test_authorized_attempt_cannot_be_deleted(self):
        self.assertEqual(self.confirm(), "AUTHORIZED")
        with self.assertRaises(IntegrityError), transaction.atomic():
            SubscriptionFinePayment.objects.filter(pk=self.attempt.pk).delete()
        self.state("AUTHORIZED", "CONFIRMED")

    def test_cancelled_attempt_cannot_be_deleted(self):
        self.uncertain()
        self.query.status.return_value.update(status="FAILED", response_code=-1,
                                              authorization_code="")
        self.assertEqual(self.recover(), "CANCELLED")
        with self.assertRaises(IntegrityError), transaction.atomic():
            SubscriptionFinePayment.objects.filter(pk=self.attempt.pk).delete()
        self.state("CANCELLED", "PENDING")
