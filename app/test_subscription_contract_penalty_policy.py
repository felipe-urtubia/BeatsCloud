"""Contract-bound penalty evidence; no external payments."""
from unittest.mock import patch
from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.utils import timezone
from .models import (Suscripcion, Usuario, WebpayTransaction,
                     SubscriptionPenaltyPolicyAcceptance as Acceptance)
from .subscription_penalty_policy import current_policy
from .subscription_quotes import create_quote, QuoteError
from .webpay_checkout_guard import create_pending_webpay_order

POLICY = {"version": "test-binding-v1", "text": "Politica ficticia de pruebas de vinculo contractual.", "fine_amount_clp": 1000}
KEY = "penalty_policy"

@override_settings(SUBSCRIPTION_PENALTY_POLICY=POLICY)
class ContractPenaltyPolicyTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.artist = User.objects.create_user(username="binding_artist")
        Usuario.objects.create(user=cls.artist, tipo_usu=Usuario.ARTISTA)
        cls.producer = Usuario.objects.create(user=User.objects.create_user(username="binding_producer"), tipo_usu=Usuario.PRODUCTOR)
        cls.other = Usuario.objects.create(user=User.objects.create_user(username="binding_other"), tipo_usu=Usuario.PRODUCTOR)
        cls.plan = Suscripcion.objects.create(user=cls.producer, detalle="Plan", descripcion="Servicios musicales", beneficios=["Mezcla"], precio=15000, activo=True, duracion_cantidad=1, duracion_unidad="meses")

    def setUp(self):
        patcher = patch("app.webpay_reconciliation.reconcile_stale_pending_for_user")
        patcher.start()
        self.addCleanup(patcher.stop)

    def accept(self, producer=None):
        terms = current_policy()
        return Acceptance.objects.create(producer=producer or self.producer, version=terms["version"], digest=terms["digest"], policy_text=terms["text"], fine_amount_clp=terms["fine_amount_clp"])

    def quote(self):
        return create_quote(self.artist.pk, self.plan)

    def checkout(self, quote):
        return create_pending_webpay_order(user=self.artist, amount=15000, suscripcion=self.plan, quote_token=quote["quote_token"], policy_acceptance_digest=quote.get("penalty_policy", {}).get("digest"))

    def test_13_missing_artist_policy_acceptance(self):
        self.accept()
        quote = self.quote()
        with self.assertRaises(QuoteError):
            create_pending_webpay_order(user=self.artist, amount=15000, suscripcion=self.plan, quote_token=quote["quote_token"])
        self.assertFalse(WebpayTransaction.objects.exists())

    def test_14_wrong_artist_policy_acceptance(self):
        self.accept()
        quote = self.quote()
        with self.assertRaises(QuoteError):
            create_pending_webpay_order(user=self.artist, amount=15000, suscripcion=self.plan, quote_token=quote["quote_token"], policy_acceptance_digest="0" * 64)
        self.assertFalse(WebpayTransaction.objects.exists())

    def test_15_api_policy_acceptance(self):
        import json
        self.accept()
        quote = self.quote()
        self.client.force_login(self.artist)
        body = {"subscription_id": self.plan.pk, "quote_token": quote["quote_token"]}
        with patch("app.api_shim._webpay_tx") as provider:
            provider.return_value.create.return_value = {"url": "https://webpay3gint.transbank.cl/webpayserver/initTransaction", "token": "fake-policy-token"}
            for extra in ({}, {"policy_acceptance_digest": "0" * 64}, {"policy_acceptance_digest": True}):
                response = self.client.post("/api/pago/", json.dumps({**body, **extra}), content_type="application/json", HTTP_X_SUBSCRIPTION_OWNER=str(self.artist.pk))
                self.assertEqual(response.status_code, 400)
                self.assertFalse(WebpayTransaction.objects.exists())
            provider.assert_not_called()
            response = self.client.post("/api/pago/", json.dumps({**body, "policy_acceptance_digest": quote[KEY]["digest"]}), content_type="application/json", HTTP_X_SUBSCRIPTION_OWNER=str(self.artist.pk))
            self.assertEqual(response.status_code, 200, response.content)
            provider.return_value.create.assert_called_once()
        self.assertEqual(WebpayTransaction.objects.get().suscripcion_snapshot["artist_policy_acceptance"]["digest"], quote[KEY]["digest"])

    def test_01_disabled_preserves_checkout(self):
        with self.settings(SUBSCRIPTION_PENALTY_POLICY=None):
            quote = self.quote()
            self.assertNotIn(KEY, quote)
            self.assertNotIn(KEY, self.checkout(quote).suscripcion_snapshot)

    def test_02_missing_acceptance_blocks_quote(self):
        with self.assertRaises(QuoteError):
            self.quote()
        self.assertFalse(WebpayTransaction.objects.exists())

    def test_03_other_acceptance_not_valid(self):
        self.accept(self.other)
        with self.assertRaises(QuoteError):
            self.quote()

    def test_04_signed_quote_and_snapshot(self):
        row = self.accept()
        quote = self.quote()
        order = self.checkout(quote)
        order.refresh_from_db()
        evidence = order.suscripcion_snapshot[KEY]
        self.assertEqual(evidence, quote[KEY])
        buyer_proof = order.suscripcion_snapshot["artist_policy_acceptance"]
        self.assertEqual(buyer_proof["buyer_id"], self.artist.pk)
        self.assertEqual(buyer_proof["digest"], evidence["digest"])
        self.assertEqual(buyer_proof["version"], evidence["version"])
        self.assertEqual(evidence["acceptance_id"], row.pk)
        self.assertEqual(evidence["producer_id"], self.producer.pk)
        self.assertEqual(evidence["digest"], row.digest)
        self.assertEqual(evidence["fine_amount_clp"], 1000)
        self.assertEqual(evidence["accepted_at"], row.accepted_at.isoformat())
        self.assertLessEqual(row.accepted_at, order.timestamp)
        self.assertEqual(order.status, WebpayTransaction.ESTADO_PENDIENTE)
        self.assertIsNone(order.fulfilled_at)

    def test_05_changed_policy_blocks_old_quote(self):
        self.accept()
        quote = self.quote()
        with self.settings(SUBSCRIPTION_PENALTY_POLICY={**POLICY, "version": "test-binding-v2", "fine_amount_clp": 2000}):
            self.accept()
            with self.assertRaises(QuoteError):
                self.checkout(quote)
        self.assertFalse(WebpayTransaction.objects.exists())

    def test_06_disabled_after_quote_requires_new_quote(self):
        self.accept()
        quote = self.quote()
        with self.settings(SUBSCRIPTION_PENALTY_POLICY=None), self.assertRaises(QuoteError):
            self.checkout(quote)
        self.assertFalse(WebpayTransaction.objects.exists())

    def test_07_enabled_after_quote_requires_new_quote(self):
        with self.settings(SUBSCRIPTION_PENALTY_POLICY=None):
            quote = self.quote()
        self.accept()
        with self.assertRaises(QuoteError):
            self.checkout(quote)
        self.assertFalse(WebpayTransaction.objects.exists())

    def test_08_reused_version_rejected(self):
        self.accept()
        with self.settings(SUBSCRIPTION_PENALTY_POLICY={**POLICY, "fine_amount_clp": 2000}), self.assertRaises(QuoteError):
            self.quote()

    def test_09_historical_snapshot_does_not_change(self):
        self.accept()
        order = self.checkout(self.quote())
        original = order.suscripcion_snapshot[KEY]
        with self.settings(SUBSCRIPTION_PENALTY_POLICY={**POLICY, "version": "test-binding-v2", "fine_amount_clp": 2000}):
            self.accept()
            order.refresh_from_db()
            self.assertEqual(order.suscripcion_snapshot[KEY], original)

    def test_10_legacy_order_not_backfilled(self):
        with self.settings(SUBSCRIPTION_PENALTY_POLICY=None):
            order = self.checkout(self.quote())
        self.accept()
        order.refresh_from_db()
        self.assertNotIn(KEY, order.suscripcion_snapshot)

    def test_11_invalid_config_fails_closed(self):
        with self.settings(SUBSCRIPTION_PENALTY_POLICY={**POLICY, "fine_amount_clp": 0}), self.assertRaises(QuoteError):
            self.quote()

    def test_12_client_cannot_change_signed_evidence(self):
        self.accept()
        quote = self.quote()
        quote[KEY]["fine_amount_clp"] = 1
        order = self.checkout(quote)
        self.assertEqual(order.suscripcion_snapshot[KEY]["fine_amount_clp"], 1000)
