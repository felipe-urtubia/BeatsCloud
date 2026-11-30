"""HTTP boundary for private economic evidence; no external payments."""
from django.contrib.auth.models import User
from django.test import TransactionTestCase, override_settings
from django.utils import timezone
from django.urls import reverse
from transbank.common.integration_type import IntegrationType
from unittest.mock import patch

from .models import SubscriptionBreachResolution, Usuario
from . import test_subscription_economic_evidence as fixtures


@override_settings(
    SUBSCRIPTION_PENALTY_POLICY=fixtures.refund.POLICY,
    SUBSCRIPTION_FINE_PROCESSING_ENABLED=True,
    SUBSCRIPTION_FINE_SDK_TEST_ENABLED=True,
    SUBSCRIPTION_REFUND_PROCESSING_ENABLED=True,
    TRANSBANK_INTEGRATION_TYPE=IntegrationType.TEST,
    TRANSBANK_COMMERCE_CODE="fine-confirm-test",
    TRANSBANK_API_KEY="fake-key",
    SECURE_SSL_REDIRECT=False,
)
class EconomicEvidenceApiTests(TransactionTestCase):
    make_report = fixtures.EconomicEvidenceTests.make_report
    register = fixtures.EconomicEvidenceTests.register
    setUp = fixtures.EconomicEvidenceTests.setUp
    confirm = fixtures.EconomicEvidenceTests.confirm
    prepare = fixtures.EconomicEvidenceTests.prepare
    run_refund = fixtures.EconomicEvidenceTests.run_refund

    def url(self):
        return reverse("api_subscription_economic_evidence")

    def read(self, user=None, query=None, **headers):
        user = user or self.producer.user
        self.client.force_login(user)
        return self.client.get(self.url(), {"resolution_id": self.resolution.pk} if query is None else query,
            **dict(dict(HTTP_X_REPORT_OWNER=str(user.pk)), **headers))

    def test_anonymous(self):
        self.assertEqual(self.client.get(self.url(), {"resolution_id": self.resolution.pk}).status_code, 401)

    def test_owner_header_required(self):
        self.client.force_login(self.producer.user)
        self.assertEqual(self.client.get(self.url(), {"resolution_id": self.resolution.pk}).status_code, 409)
        self.assertEqual(self.read(HTTP_X_REPORT_OWNER=str(self.artist.user_id)).status_code, 409)

    def test_pending_and_no_cache(self):
        self.resolution.refresh_from_db()
        before = self.resolution.updated_at
        with patch("app.subscription_refund_gateway._new_transaction") as provider:
            response = self.read()
            provider.assert_not_called()
        self.factory.assert_not_called()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["owner_id"], str(self.producer.user_id))
        self.assertEqual(response.json()["kind"], "fine")
        self.assertEqual(response.json()["status"], "PENDING")
        self.assertIsNone(response.json()["receipt"])
        self.assertIn("no-store", response["Cache-Control"])
        self.assertIn("X-Report-Owner", response["Vary"])
        self.resolution.refresh_from_db()
        self.assertEqual(self.resolution.updated_at, before)

    def test_invalid_parameters(self):
        for query in ({}, {"resolution_id": "0"}, {"resolution_id": "-1"},
                      {"resolution_id": "9" * 20}, {"resolution_id": "1.5"},
                      {"resolution_id": self.resolution.pk, "owner_id": self.artist.user_id},
                      {"resolution_id": [self.resolution.pk, self.resolution.pk]}):
            self.assertEqual(self.read(query=query).status_code, 400)

    def test_methods_read_only(self):
        self.client.force_login(self.producer.user)
        for method in (self.client.post, self.client.put, self.client.delete):
            self.assertEqual(method(self.url(), HTTP_X_REPORT_OWNER=str(self.producer.user_id)).status_code, 405)
        self.factory.assert_not_called()

    def test_other_owner_and_admin_denied(self):
        other = Usuario.objects.create(user=User.objects.create_user(username="api_evidence_other"), tipo_usu=Usuario.PRODUCTOR)
        for actor in (other.user, self.admin):
            self.assertEqual(self.read(user=actor).status_code, 404)
        self.assertEqual(self.read(query={"resolution_id": 9223372036854775807}).status_code, 404)

    def test_closed_profile_denied(self):
        Usuario.objects.filter(pk=self.producer.pk).update(cuenta_cerrada_en=timezone.now())
        # Authentication backend may invalidate the session before the view.
        self.assertIn(self.read().status_code, (401, 404))

    def test_confirmed_fine_private(self):
        self.assertEqual(self.confirm(), "AUTHORIZED")
        response = self.read()
        self.assertEqual(response.status_code, 200)
        receipt = response.json()["receipt"]
        self.assertEqual(receipt["amount_clp"], 1000)
        self.assertEqual(receipt["environment"], "TEST")
        self.assertFalse(receipt["bank_settlement_verified"])
        for secret in (self.attempt.webpay_token, self.attempt.session_id,
                       self.attempt.payment_merchant_fingerprint, "ABC123"):
            self.assertNotContains(response, secret)
        self.gateway.commit.assert_called_once()
        artist = self.read(user=self.artist.user).json()
        self.assertEqual(artist["kind"], "refund")
        self.assertIsNone(artist["receipt"])

    def test_confirmed_refund_private(self):
        self.prepare()
        self.assertEqual(self.run_refund(), "CONFIRMED")
        data = self.read(user=self.artist.user).json()
        self.assertEqual(data["receipt"]["amount_clp"], 15000)
        self.assertEqual(data["receipt"]["kind"], "refund")
        self.assertIsNone(self.read().json()["receipt"])

    def test_inconsistent_evidence(self):
        self.confirm()
        SubscriptionBreachResolution.objects.filter(pk=self.resolution.pk).update(fine_reference="invalid")
        data = self.read().json()
        self.assertEqual(data["status"], "REVIEW_REQUIRED")
        self.assertIsNone(data["receipt"])
