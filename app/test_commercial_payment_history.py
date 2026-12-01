"""Commercial history constraints with synthetic captures."""

from django.contrib.auth.models import User
from django.db import IntegrityError, transaction
from django.test import TestCase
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
    WebpayTransaction,
)


class CommercialPaymentHistoryTests(TestCase):

    def setUp(self):
        self.buyer = User.objects.create_user(
            username="ddpb90-history-buyer"
        )

        self.artist = Usuario.objects.create(
            user=self.buyer,
            tipo_usu=Usuario.ARTISTA,
        )

        self.other = User.objects.create_user(
            username="ddpb90-history-other"
        )

        self.other_artist = Usuario.objects.create(
            user=self.other,
            tipo_usu=Usuario.ARTISTA,
        )

        producer = Usuario.objects.create(
            user=User.objects.create_user(
                username="ddpb90-history-producer"
            ),
            tipo_usu=Usuario.PRODUCTOR,
        )

        genre = Genero_Musical.objects.create(
            descripcion=Genero_Musical.POP,
        )

        self.track = Track.objects.create(
            nombre_track="Commercial history fixture",
            precio=1000,
            usuario=producer,
            genero=genre,
            track="canciones/history.mp3",
            preview="previews/history.mp3",
            media_status="ready",
        )

        self.order = PaymentOrder.objects.create(
            buyer=self.buyer,
            kind="CART",
            amount_clp=1190,
            currency="CLP",
            status="REVIEW_REQUIRED",
            cart_snapshot=[{
                "venta_id": 1,
                "track_id": self.track.pk,
                "precio": 1000,
                "iva": 190,
            }],
        )

    def capture(self, environment="LIVE"):
        return PaymentAttempt.objects.create(
            order=self.order,
            provider="PAYPAL",
            environment=environment,
            merchant_fingerprint="a" * 64,
            currency="USD",
            amount_minor=119,
            provider_reference="FIXTUREORDER90",
            capture_reference="FIXTURECAPTURE90",
            capture_verified_at=timezone.now(),
            status="CAPTURED",
        )

    def purchase(self, attempt, **changes):
        data = dict(
            usuario=self.artist,
            track=self.track,
            origen_adquisicion=HistorialCompra.ORIGEN_PAYPAL,
            payment_attempt=attempt,
        )
        data.update(changes)
        return HistorialCompra.objects.create(**data)

    def sale(self, attempt, **changes):
        data = dict(
            comprador=self.buyer,
            track=self.track,
            precio=1000,
            payment_attempt=attempt,
        )
        data.update(changes)
        return HistorialVenta.objects.create(**data)

    def test_legacy_history_remains_compatible(self):
        for origin in ("unknown", "free", "webpay"):
            row = HistorialCompra.objects.create(
                usuario=self.artist,
                track=self.track,
                origen_adquisicion=origin,
            )
            self.assertIsNone(row.payment_attempt_id)

        row = self.sale(None)
        self.assertIsNone(row.payment_attempt_id)

    def test_paypal_origin_requires_capture(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                self.purchase(None)

    def test_sandbox_cannot_create_commercial_history(self):
        attempt = self.capture("TEST")

        for operation in (self.purchase, self.sale):
            with self.assertRaises(IntegrityError):
                with transaction.atomic():
                    operation(attempt)

        self.assertFalse(HistorialCompra.objects.exists())
        self.assertFalse(HistorialVenta.objects.exists())
        self.assertFalse(Licencia.objects.exists())

    def test_synthetic_live_capture_can_link_history(self):
        attempt = self.capture()

        purchase = self.purchase(attempt)
        sale = self.sale(attempt)

        self.assertEqual(
            purchase.payment_attempt_id, attempt.pk
        )
        self.assertEqual(
            sale.payment_attempt_id, attempt.pk
        )

        self.assertFalse(WebpayTransaction.objects.exists())

    def test_foreign_buyer_rejected(self):
        attempt = self.capture()

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                self.purchase(
                    attempt, usuario=self.other_artist
                )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                self.sale(attempt, comprador=self.other)

    def test_incorrect_sale_amount_rejected(self):
        attempt = self.capture()

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                self.sale(attempt, precio=9999)

    def test_duplicate_history_rejected(self):
        attempt = self.capture()

        for operation in (self.purchase, self.sale):
            operation(attempt)

            with self.assertRaises(IntegrityError):
                with transaction.atomic():
                    operation(attempt)

    def test_linked_history_cannot_be_modified_or_deleted(self):
        attempt = self.capture()
        purchase = self.purchase(attempt)
        sale = self.sale(attempt)

        for model, row in (
            (HistorialCompra, purchase),
            (HistorialVenta, sale),
        ):
            with self.assertRaises(IntegrityError):
                with transaction.atomic():
                    model.objects.filter(
                        pk=row.pk
                    ).update(payment_attempt=None)

            with self.assertRaises(IntegrityError):
                with transaction.atomic():
                    model.objects.filter(
                        pk=row.pk
                    ).delete()

    def test_legacy_origin_cannot_be_reassigned(self):
        attempt = self.capture()

        purchase = HistorialCompra.objects.create(
            usuario=self.artist,
            track=self.track,
            origen_adquisicion="webpay",
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                HistorialCompra.objects.filter(
                    pk=purchase.pk
                ).update(
                    origen_adquisicion="paypal",
                    payment_attempt=attempt,
                )
