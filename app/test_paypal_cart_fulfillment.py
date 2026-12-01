"""Atomic cart delivery with synthetic LIVE records only."""

from unittest.mock import patch
from decimal import Decimal
from types import SimpleNamespace

from django.core import signing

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
    Track,
    Usuario,
    Venta,
    WebpayTransaction,
)
from .payment_orders import (
    PaymentOrderError,
    reserve_cart_order,
)
from .license_service import LicenseError, verify_license
from .paypal_license_service import issue_paypal_license
from .paypal_cart_fulfillment import fulfill_paypal_cart


@override_settings(
    PAYPAL_COMMERCIAL_FULFILLMENT_ENABLED=True,
    LICENSE_SIGNING_KEY="ddpb90-cart-fulfillment-test-key-2026",
    LICENSE_SIGNING_KEY_FALLBACKS=(),
)
class PayPalCartFulfillmentTests(TestCase):

    def setUp(self):

        self.buyer = User.objects.create_user(
            username="ddpb90-fulfillment-buyer"
        )

        self.artist = Usuario.objects.create(
            user=self.buyer,
            tipo_usu=Usuario.ARTISTA,
        )

        self.other = User.objects.create_user(
            username="ddpb90-fulfillment-other"
        )

        Usuario.objects.create(
            user=self.other,
            tipo_usu=Usuario.ARTISTA,
        )

        producer = Usuario.objects.create(
            user=User.objects.create_user(
                username="ddpb90-fulfillment-producer"
            ),
            tipo_usu=Usuario.PRODUCTOR,
        )

        genre = Genero_Musical.objects.create(
            descripcion=Genero_Musical.POP,
        )

        self.tracks = []
        self.sales = []

        for index, price in enumerate((1000, 2000), 1):

            track = Track.objects.create(
                nombre_track=f"Commercial fixture {index}",
                precio=price,
                usuario=producer,
                genero=genre,
                track=f"canciones/fulfillment{index}.mp3",
                preview=f"previews/fulfillment{index}.mp3",
                media_status="ready",
            )

            sale = Venta.objects.create(
                detalle=track.nombre_track,
                fecha=timezone.now().date(),
                precio=price,
                iva=int(round(price * 0.19)),
                precio_total=price + int(round(price * 0.19)),
                usuario_id=self.artist,
                track=track,
            )

            self.tracks.append(track)
            self.sales.append(sale)

        self.order = reserve_cart_order(
            buyer_id=self.buyer.pk,
            expected_amount_clp=3570,
        )

        self.order.status = "REVIEW_REQUIRED"
        self.order.save(update_fields=["status"])

    def capture(
        self,
        environment="LIVE",
        rate=Decimal("1000"),
        amount_minor=357,
    ):

        return PaymentAttempt.objects.create(
            order=self.order,
            provider="PAYPAL",
            environment=environment,
            merchant_fingerprint="a" * 64,
            currency="USD",
            amount_minor=amount_minor,
            exchange_rate_clp_per_usd=rate,
            provider_reference="FULFILLMENTORDER90",
            capture_reference="FULFILLMENTCAPTURE90",
            capture_verified_at=timezone.now(),
            status="CAPTURED",
        )

    def fulfill(self, attempt, buyer=None):

        return fulfill_paypal_cart(
            buyer_id=(buyer or self.buyer).pk,
            attempt_id=attempt.public_id,
        )

    def assert_pending_delivery(self, attempt):

        self.order.refresh_from_db()
        attempt.refresh_from_db()

        self.assertEqual(
            self.order.status, "REVIEW_REQUIRED"
        )

        self.assertEqual(attempt.status, "CAPTURED")

        self.assertIsNone(
            self.order.commercial_fulfilled_at
        )

        self.assertFalse(
            HistorialCompra.objects.filter(
                payment_attempt=attempt
            ).exists()
        )

        self.assertFalse(
            HistorialVenta.objects.filter(
                payment_attempt=attempt
            ).exists()
        )

        self.assertFalse(Licencia.objects.exists())

        self.assertEqual(
            Venta.objects.filter(
                pk__in=[sale.pk for sale in self.sales]
            ).count(),
            2,
        )

    def test_complete_two_track_order(self):

        attempt = self.capture()
        result = self.fulfill(attempt)

        self.assertTrue(result["fulfilled"])
        self.assertEqual(result["purchase_count"], 2)

        self.order.refresh_from_db()

        self.assertEqual(self.order.status, "FULFILLED")

        self.assertEqual(
            self.order.commercial_fulfilled_attempt_id,
            attempt.pk,
        )

        self.assertEqual(HistorialCompra.objects.count(), 2)
        self.assertEqual(HistorialVenta.objects.count(), 2)
        self.assertEqual(Licencia.objects.count(), 2)

        self.assertTrue(
            all(verify_license(item)
                for item in Licencia.objects.all())
        )

        self.assertFalse(Venta.objects.exists())
        self.assertFalse(WebpayTransaction.objects.exists())

    def test_repeated_delivery_is_idempotent(self):

        attempt = self.capture()

        first = self.fulfill(attempt)
        second = self.fulfill(attempt)

        self.assertEqual(first, second)
        self.assertEqual(HistorialCompra.objects.count(), 2)
        self.assertEqual(HistorialVenta.objects.count(), 2)
        self.assertEqual(Licencia.objects.count(), 2)

    def test_sandbox_cannot_grant_entitlements(self):

        attempt = self.capture("TEST")

        with self.assertRaises(PaymentOrderError):
            self.fulfill(attempt)

        self.assert_pending_delivery(attempt)

    @override_settings(
        PAYPAL_COMMERCIAL_FULFILLMENT_ENABLED=False
    )
    def test_disabled_service_cannot_deliver(self):

        attempt = self.capture()

        with self.assertRaises(PaymentOrderError):
            self.fulfill(attempt)

        self.assert_pending_delivery(attempt)

    def test_other_buyer_cannot_deliver(self):

        attempt = self.capture()

        with self.assertRaises(PaymentOrderError):
            self.fulfill(attempt, buyer=self.other)

        self.assert_pending_delivery(attempt)

    def test_modified_cart_requires_review(self):

        attempt = self.capture()

        Venta.objects.filter(
            pk=self.sales[0].pk
        ).update(
            precio=9999,
            precio_total=10189,
        )

        with self.assertRaises(PaymentOrderError):
            self.fulfill(attempt)

        self.assert_pending_delivery(attempt)

    def test_already_purchased_track_prevents_delivery(self):

        attempt = self.capture()

        HistorialCompra.objects.create(
            usuario=self.artist,
            track=self.tracks[0],
            origen_adquisicion="free",
        )

        with self.assertRaises(PaymentOrderError):
            self.fulfill(attempt)

        self.assert_pending_delivery(attempt)

        self.assertEqual(HistorialCompra.objects.count(), 1)

    def test_second_license_failure_rolls_back_everything(self):

        attempt = self.capture()
        calls = []

        def issue(purchase, captured_attempt):

            calls.append(purchase.pk)

            if len(calls) == 2:
                raise LicenseError(
                    "Simulated second license failure."
                )

            return issue_paypal_license(
                purchase, captured_attempt
            )

        with patch(
            "app.paypal_cart_fulfillment.issue_paypal_license",
            side_effect=issue,
        ):
            with self.assertRaises(LicenseError):
                self.fulfill(attempt)

        self.assertEqual(len(calls), 2)

        self.assert_pending_delivery(attempt)

        self.assertTrue(self.fulfill(attempt)["fulfilled"])

        self.assertEqual(Licencia.objects.count(), 2)

    def test_database_rejects_incomplete_fulfillment(self):

        attempt = self.capture()

        with self.assertRaises(IntegrityError):
            with transaction.atomic():

                PaymentOrder.objects.filter(
                    pk=self.order.pk
                ).update(
                    status="FULFILLED",
                    commercial_fulfilled_attempt=attempt,
                    commercial_fulfilled_at=timezone.now(),
                )

        self.assert_pending_delivery(attempt)

    def test_fulfilled_order_is_immutable(self):

        attempt = self.capture()
        self.fulfill(attempt)

        with self.assertRaises(IntegrityError):
            with transaction.atomic():

                PaymentOrder.objects.filter(
                    pk=self.order.pk
                ).update(
                    status="REVIEW_REQUIRED",
                    commercial_fulfilled_attempt=None,
                    commercial_fulfilled_at=None,
                )

        self.order.refresh_from_db()

        self.assertEqual(self.order.status, "FULFILLED")
        self.assertEqual(Licencia.objects.count(), 2)


    def test_missing_exchange_rate_blocks_delivery(self):

        attempt = self.capture(rate=None)

        with self.assertRaises(PaymentOrderError):
            self.fulfill(attempt)

        self.assert_pending_delivery(attempt)

    def test_database_rejects_incorrect_conversion(self):

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                self.capture(amount_minor=1)

        self.assertFalse(
            PaymentAttempt.objects.filter(
                order=self.order
            ).exists()
        )

    def test_exchange_rate_is_immutable_before_capture(self):

        attempt = PaymentAttempt.objects.create(
            order=self.order,
            provider="PAYPAL",
            environment="TEST",
            currency="USD",
            merchant_fingerprint="a" * 64,
            amount_minor=357,
            exchange_rate_clp_per_usd=Decimal("1000"),
            status="STARTING",
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                PaymentAttempt.objects.filter(
                    pk=attempt.pk
                ).update(
                    exchange_rate_clp_per_usd=Decimal("2000")
                )

        attempt.refresh_from_db()

        self.assertEqual(
            attempt.exchange_rate_clp_per_usd,
            Decimal("1000"),
        )

    @override_settings(
        PAYPAL_SANDBOX_ENABLED=True,
        PAYPAL_SANDBOX_CLP_PER_USD="1000",
        DEBUG=True,
    )
    def test_signed_quote_rate_is_persisted(self):

        from .paypal_checkout import (
            _terms, _reserve, SALT,
        )

        self.order.status = "OPEN"
        self.order.save(update_fields=["status"])

        client = SimpleNamespace(
            merchant_fingerprint="a" * 64
        )

        terms = _terms(self.order, client)

        token = signing.dumps(
            terms,
            salt=SALT,
        )

        attempt = _reserve(
            buyer_id=self.buyer.pk,
            public_id=self.order.public_id,
            quote_token=token,
            client=client,
        )

        attempt.refresh_from_db()

        self.assertEqual(
            attempt.exchange_rate_clp_per_usd,
            Decimal("1000"),
        )

        self.assertEqual(
            attempt.amount_minor, 357
        )

        self.assertEqual(
            attempt.environment, "TEST"
        )

    @override_settings(
        PAYPAL_SANDBOX_CLP_PER_USD="2000"
    )
    def test_current_rate_does_not_change_original_payment(self):

        attempt = self.capture(
            rate=Decimal("1000"),
            amount_minor=357,
        )

        result = self.fulfill(attempt)

        self.assertTrue(result["fulfilled"])

    def test_half_up_rounding_is_exact(self):

        attempt = self.capture(
            rate=Decimal("2000"),
            amount_minor=179,
        )

        self.assertTrue(
            self.fulfill(attempt)["fulfilled"]
        )

    def test_database_blocks_delivery_without_rate(self):

        attempt = self.capture(rate=None)

        for item in self.order.cart_snapshot:

            purchase = HistorialCompra.objects.create(
                usuario=self.artist,
                track_id=item["track_id"],
                origen_adquisicion="paypal",
                payment_attempt=attempt,
            )

            HistorialVenta.objects.create(
                comprador=self.buyer,
                track_id=item["track_id"],
                precio=item["precio"],
                payment_attempt=attempt,
            )

            issue_paypal_license(
                purchase, attempt
            )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():

                PaymentOrder.objects.filter(
                    pk=self.order.pk
                ).update(
                    status="FULFILLED",
                    commercial_fulfilled_attempt=attempt,
                    commercial_fulfilled_at=timezone.now(),
                )

        self.order.refresh_from_db()

        self.assertEqual(
            self.order.status, "REVIEW_REQUIRED"
        )
