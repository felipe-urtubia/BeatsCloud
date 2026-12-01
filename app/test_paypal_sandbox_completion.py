from django.contrib.auth.models import User
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.utils import timezone

from .models import (
    Genero_Musical,
    HistorialCompra,
    HistorialVenta,
    Licencia,
    PaymentAttempt,
    PaymentOrder,
    Suscripcion,
    Track,
    Usuario,
    Venta,
    WebpayTransaction,
)
from .payment_orders import (
    PaymentOrderError,
    reserve_cart_order,
    reserve_subscription_order,
    cancel_unstarted_order,
)
from .paypal_sandbox_completion import complete_sandbox_order
from .subscription_quotes import create_quote
from .subscription_membership import has_active_subscription


@override_settings(DEBUG=True, PAYPAL_SANDBOX_ENABLED=True)
class PayPalSandboxCompletionTests(TestCase):

    def setUp(self):

        self.buyer = User.objects.create_user(
            username="ddpb90-close-buyer"
        )
        self.artist = Usuario.objects.create(
            user=self.buyer,
            tipo_usu=Usuario.ARTISTA,
        )

        self.other = User.objects.create_user(
            username="ddpb90-close-other"
        )
        Usuario.objects.create(
            user=self.other,
            tipo_usu=Usuario.ARTISTA,
        )

        producer = Usuario.objects.create(
            user=User.objects.create_user(
                username="ddpb90-close-producer"
            ),
            tipo_usu=Usuario.PRODUCTOR,
        )

        genre = Genero_Musical.objects.create(
            descripcion=Genero_Musical.POP,
        )

        self.track = Track.objects.create(
            nombre_track="Sandbox completion",
            precio=1000,
            usuario=producer,
            genero=genre,
            track="canciones/sandbox.mp3",
            preview="previews/sandbox.mp3",
            media_status="ready",
        )

        self.sale = Venta.objects.create(
            detalle="Sandbox completion",
            fecha=timezone.now().date(),
            precio=1000,
            iva=190,
            precio_total=1190,
            usuario_id=self.artist,
            track=self.track,
        )

        self.plan = Suscripcion.objects.create(
            user=producer,
            detalle="Plan Sandbox",
            precio=1190,
        )

        self.order = reserve_cart_order(
            buyer_id=self.buyer.pk,
            expected_amount_clp=1190,
        )

    def capture(self, environment="TEST", captured=True):

        attempt = PaymentAttempt.objects.create(
            order=self.order,
            provider="PAYPAL",
            environment=environment,
            merchant_fingerprint="a" * 64,
            currency="USD",
            amount_minor=119,
            provider_reference="SANDBOXORDER90",
            status="PENDING",
        )

        if captured:
            attempt.status = "CAPTURED"
            attempt.capture_reference = "SANDBOXCAPTURE90"
            attempt.capture_verified_at = timezone.now()
            attempt.save(update_fields=[
                "status",
                "capture_reference",
                "capture_verified_at",
            ])

        self.order.status = "REVIEW_REQUIRED"
        self.order.save(update_fields=["status"])

        return attempt

    def complete(self, attempt, buyer=None):
        return complete_sandbox_order(
            buyer_id=(buyer or self.buyer).pk,
            attempt_id=attempt.public_id,
        )

    def assert_no_commercial_delivery(self):
        self.assertFalse(HistorialCompra.objects.exists())
        self.assertFalse(HistorialVenta.objects.exists())
        self.assertFalse(Licencia.objects.exists())
        self.assertFalse(WebpayTransaction.objects.exists())
        self.assertFalse(
            self.artist.sus.filter(pk=self.plan.pk).exists()
        )
        self.assertFalse(
            has_active_subscription(self.buyer.pk, self.plan.pk)
        )

        self.sale.refresh_from_db()
        self.assertFalse(self.sale.completada)

    def test_cart_completion_without_delivery(self):
        attempt = self.capture()
        result = self.complete(attempt)

        self.order.refresh_from_db()

        self.assertEqual(self.order.status, "TEST_COMPLETED")
        self.assertEqual(
            self.order.sandbox_completed_attempt_id,
            attempt.pk,
        )
        self.assertIsNotNone(self.order.sandbox_completed_at)

        self.assertTrue(result["test_completed"])
        self.assertFalse(result["fulfilled"])
        self.assertFalse(
            result["commercial_entitlements_granted"]
        )

        self.assert_no_commercial_delivery()

        new_order = reserve_cart_order(
            buyer_id=self.buyer.pk,
            expected_amount_clp=1190,
        )

        self.assertNotEqual(new_order.pk, self.order.pk)

    def test_idempotent_completion(self):
        attempt = self.capture()
        first = self.complete(attempt)
        second = self.complete(attempt)
        self.assertEqual(first, second)
        self.assert_no_commercial_delivery()

    def test_other_buyer_rejected(self):
        attempt = self.capture()

        with self.assertRaises(PaymentOrderError):
            self.complete(attempt, buyer=self.other)

        self.order.refresh_from_db()
        self.assertEqual(self.order.status, "REVIEW_REQUIRED")

    def test_pending_capture_rejected(self):
        attempt = self.capture(captured=False)

        with self.assertRaises(PaymentOrderError):
            self.complete(attempt)

    def test_live_capture_rejected(self):
        attempt = self.capture(environment="LIVE")

        with self.assertRaises(PaymentOrderError):
            self.complete(attempt)

    @override_settings(PAYPAL_SANDBOX_ENABLED=False)
    def test_disabled_rejected(self):
        attempt = self.capture()

        with self.assertRaises(PaymentOrderError):
            self.complete(attempt)

    @override_settings(DEBUG=False)
    def test_production_rejected(self):
        attempt = self.capture()

        with self.assertRaises(PaymentOrderError):
            self.complete(attempt)

    def test_subscription_without_activation(self):

        cancel_unstarted_order(
            buyer_id=self.buyer.pk,
            public_id=self.order.public_id,
        )

        self.order = reserve_subscription_order(
            buyer_id=self.buyer.pk,
            subscription_id=self.plan.pk,
            quote_token=create_quote(
                self.buyer.pk,
                self.plan,
            )["quote_token"],
        )

        attempt = self.capture()
        result = self.complete(attempt)

        self.assertEqual(result["status"], "TEST_COMPLETED")
        self.assert_no_commercial_delivery()

    def test_database_requires_completion_evidence(self):

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                PaymentOrder.objects.filter(
                    pk=self.order.pk
                ).update(status="TEST_COMPLETED")

        self.order.refresh_from_db()
        self.assertEqual(self.order.status, "OPEN")
