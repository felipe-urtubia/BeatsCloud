"""Read-only evidence tests; all provider calls are simulated."""
import json
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.test import TransactionTestCase, override_settings
from django.utils import timezone
from transbank.common.integration_type import IntegrationType

from .models import SubscriptionBreachResolution, Usuario
from . import test_subscription_fine_confirmation as fine
from . import test_subscription_refunds as refund
from .subscription_economic_evidence import economic_evidence


@override_settings(
    SUBSCRIPTION_PENALTY_POLICY=refund.POLICY,
    SUBSCRIPTION_FINE_PROCESSING_ENABLED=True,
    SUBSCRIPTION_FINE_SDK_TEST_ENABLED=True,
    SUBSCRIPTION_REFUND_PROCESSING_ENABLED=True,
    TRANSBANK_INTEGRATION_TYPE=IntegrationType.TEST,
    TRANSBANK_COMMERCE_CODE="fine-confirm-test",
    TRANSBANK_API_KEY="fake-key",
)
class EconomicEvidenceTests(TransactionTestCase):
    make_report = fine.FineConfirmationTests.make_report
    register = fine.FineConfirmationTests.register
    setUp = fine.FineConfirmationTests.setUp
    confirm = fine.FineConfirmationTests.confirm
    prepare = refund.SubscriptionRefundTests.prepare
    run_refund = refund.SubscriptionRefundTests.run_refund

    def evidence(self, owner=None):
        return economic_evidence(resolution_id=self.resolution.pk,
            owner_id=self.producer.user_id if owner is None else owner)

    def test_pending_no_receipt(self):
        data = self.evidence()
        self.assertEqual(data["status"], "PENDING")
        self.assertIsNone(data["receipt"])

    def test_fine_confirmed_receipt(self):
        self.assertEqual(self.confirm(), "AUTHORIZED")
        data = self.evidence()
        self.assertEqual(data["status"], "CONFIRMED")
        self.assertEqual(data["receipt"]["amount_clp"], 1000)
        self.assertEqual(data["receipt"]["environment"], "TEST")
        self.assertFalse(data["receipt"]["bank_settlement_verified"])
        self.assertEqual(data["receipt"]["kind"], "fine")

    def test_artist_sees_only_refund(self):
        self.confirm()
        data = self.evidence(self.artist.user_id)
        self.assertEqual(data["kind"], "refund")
        self.assertEqual(data["amount_clp"], 15000)
        self.assertIsNone(data["receipt"])

    def test_refund_confirmed_receipt(self):
        self.prepare()
        self.assertEqual(self.run_refund(), "CONFIRMED")
        data = self.evidence(self.artist.user_id)
        self.assertEqual(data["receipt"]["kind"], "refund")
        self.assertEqual(data["receipt"]["amount_clp"], 15000)
        self.assertIsNone(self.evidence()["receipt"])

    def test_wrong_owner_denied(self):
        other = Usuario.objects.create(user=User.objects.create_user(username="other_evidence"), tipo_usu=Usuario.PRODUCTOR)
        for owner in (other.user_id, self.admin.pk):
            with self.assertRaises(ValidationError):
                self.evidence(owner)

    def test_closed_owner_denied(self):
        Usuario.objects.filter(pk=self.producer.pk).update(cuenta_cerrada_en=timezone.now())
        with self.assertRaises(ValidationError):
            self.evidence()

    def test_no_sensitive_fields(self):
        self.confirm()
        data = self.evidence()
        encoded = json.dumps(data)
        for secret in (self.attempt.webpay_token, self.attempt.session_id,
                       self.attempt.payment_merchant_fingerprint, "ABC123"):
            self.assertNotIn(secret, encoded)
        for field in ("webpay_token", "session_id", "authorization_code", "api_key"):
            self.assertNotIn(field, encoded)

    def test_inconsistent_fine_reference_no_receipt(self):
        self.confirm()
        SubscriptionBreachResolution.objects.filter(pk=self.resolution.pk).update(fine_reference="invalid")
        data = self.evidence()
        self.assertEqual(data["status"], "REVIEW_REQUIRED")
        self.assertIsNone(data["receipt"])

    def test_inconsistent_refund_reference_no_receipt(self):
        self.prepare()
        self.run_refund()
        SubscriptionBreachResolution.objects.filter(pk=self.resolution.pk).update(refund_reference="invalid")
        data = self.evidence(self.artist.user_id)
        self.assertEqual(data["status"], "REVIEW_REQUIRED")
        self.assertIsNone(data["receipt"])

    def test_read_does_not_recontact_provider_or_change_rows(self):
        self.confirm()
        self.resolution.refresh_from_db()
        before = self.resolution.updated_at
        with patch("app.subscription_refund_gateway._new_transaction") as provider:
            with self.settings(TRANSBANK_COMMERCE_CODE="rotated-merchant"):
                self.assertIsNotNone(self.evidence()["receipt"])
            provider.assert_not_called()
        self.gateway.commit.assert_called_once()
        self.resolution.refresh_from_db()
        self.assertEqual(self.resolution.updated_at, before)
