"""Subscription contract preparation in isolated PostgreSQL; no commercial activation."""
from datetime import datetime, timezone as dt_timezone
from decimal import Decimal
from copy import deepcopy
from django.test import TestCase
from django.utils import timezone

from . import test_payment_order_service as fixtures
from .models import PaymentAttempt, PaymentOrder, WebpayTransaction, HistorialCompra, HistorialVenta, Licencia
from .payment_orders import PaymentOrderError
from .paypal_subscription_contract import prepare_paypal_subscription, subscription_contract_terms
from .subscription_membership import has_active_subscription


class PayPalSubscriptionContractTests(TestCase):
    subscription = fixtures.PaymentOrderServiceTests.subscription

    def setUp(self):
        fixtures.PaymentOrderServiceTests.setUp(self)
        self.plan.descripcion = "Contrato original"
        self.plan.beneficios = ["Acceso original"]
        self.plan.save(update_fields=["descripcion", "beneficios"])
        self.order = self.subscription()
        self.order.status = "REVIEW_REQUIRED"
        self.order.save(update_fields=["status"])

    def capture(self, environment="LIVE", rate=Decimal("1000"), status="CAPTURED"):
        return PaymentAttempt.objects.create(
            order=self.order, provider="PAYPAL", environment=environment,
            merchant_fingerprint="a" * 64, currency="USD", amount_minor=119,
            exchange_rate_clp_per_usd=rate, provider_reference="SUBORDER90",
            capture_reference="SUBCAPTURE90" if status == "CAPTURED" else None,
            capture_verified_at=timezone.now() if status == "CAPTURED" else None,
            status=status,
        )

    def prepare(self, attempt, buyer=None):
        return prepare_paypal_subscription(buyer_id=(buyer or self.buyer).pk, attempt_id=attempt.public_id)

    def assert_no_delivery(self):
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, "REVIEW_REQUIRED")
        self.assertIsNone(self.order.commercial_fulfilled_at)
        self.assertFalse(self.artist.sus.filter(pk=self.plan.pk).exists())
        self.assertFalse(HistorialCompra.objects.exists())
        self.assertFalse(HistorialVenta.objects.exists())
        self.assertFalse(Licencia.objects.exists())

    def test_prepare_preserves_snapshot_without_activation(self):
        result = self.prepare(self.capture())
        self.assertEqual(result["contract"], self.order.subscription_snapshot)
        self.assertEqual(result["amount_minor"], 119)
        self.assertFalse(result["fulfilled"])
        self.assertFalse(result["commercial_entitlements_granted"])
        self.assertFalse(has_active_subscription(self.buyer.pk, self.plan.pk))
        self.assertFalse(WebpayTransaction.objects.exists())
        self.assert_no_delivery()

    def test_plan_changes_do_not_change_original_contract(self):
        self.plan.precio = 9000
        self.plan.duracion_cantidad = 2
        self.plan.descripcion = "Updated"
        self.plan.save(update_fields=["precio", "duracion_cantidad", "descripcion"])
        result = self.prepare(self.capture())
        self.assertEqual(result["contract"]["precio"], 1190)
        self.assertEqual(result["contract"]["duracion_cantidad"], 1)
        self.assertEqual(result["contract"]["descripcion"], "Contrato original")
        self.assert_no_delivery()

    def test_other_buyer_rejected(self):
        with self.assertRaises(PaymentOrderError):
            self.prepare(self.capture(), self.other)
        self.assert_no_delivery()

    def test_sandbox_rejected(self):
        with self.assertRaises(PaymentOrderError):
            self.prepare(self.capture(environment="TEST"))
        self.assert_no_delivery()

    def test_pending_capture_rejected(self):
        with self.assertRaises(PaymentOrderError):
            self.prepare(self.capture(status="PENDING"))
        self.assert_no_delivery()

    def test_missing_rate_rejected(self):
        with self.assertRaises(PaymentOrderError):
            self.prepare(self.capture(rate=None))
        self.assert_no_delivery()

    def test_existing_webpay_membership_blocks_preparation(self):
        attempt = self.capture()
        WebpayTransaction.objects.create(user=self.buyer, buy_order="ddpb90-sub-active", session_id="fixture", amount=1190,
            suscripcion=self.plan, status="AUTHORIZED", fulfilled_at=timezone.now())
        self.assertTrue(has_active_subscription(self.buyer.pk, self.plan.pk))
        with self.assertRaises(PaymentOrderError):
            self.prepare(attempt)
        self.assert_no_delivery()

    def test_calendar_month_handles_leap_year(self):
        start = datetime(2028, 1, 31, 12, tzinfo=dt_timezone.utc)
        result = subscription_contract_terms(self.order, start)
        self.assertEqual(result["prospective_expires_at"], "2028-02-29T12:00:00+00:00")

    def test_invalid_benefits_rejected(self):
        self.order.subscription_snapshot = deepcopy(self.order.subscription_snapshot)
        self.order.subscription_snapshot["beneficios"] = [123]
        with self.assertRaises(PaymentOrderError):
            subscription_contract_terms(self.order, timezone.now())

    def test_policy_consent_mismatch_rejected(self):
        self.order.subscription_snapshot = deepcopy(self.order.subscription_snapshot)
        self.order.subscription_snapshot.update(
            penalty_policy={"digest": "a" * 64, "version": 1},
            artist_policy_acceptance={"buyer_id": self.buyer.pk, "digest": "b" * 64,
                                      "version": 1, "accepted_at": self.order.created_at.isoformat()},
        )
        with self.assertRaises(PaymentOrderError):
            subscription_contract_terms(self.order, timezone.now())
