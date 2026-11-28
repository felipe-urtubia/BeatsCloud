"""Pruebas del checkout con cotizaciones DDPB-62."""

from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone

from .models import Suscripcion, Usuario, WebpayTransaction
from .subscription_quotes import (
    QUOTE_MAX_AGE,
    QuoteError,
    create_quote,
)
from .webpay_checkout_guard import (
    PaymentStartBlocked,
    create_pending_webpay_order,
)


class SubscriptionCheckoutQuoteTests(TestCase):

    @classmethod
    def setUpTestData(cls):

        cls.artist = User.objects.create_user(
            username="checkout_quote_artist"
        )

        cls.other = User.objects.create_user(
            username="checkout_quote_other"
        )

        cls.producer = User.objects.create_user(
            username="checkout_quote_producer"
        )

        cls.artist_profile = Usuario.objects.create(
            user=cls.artist,
            tipo_usu=Usuario.ARTISTA,
        )

        Usuario.objects.create(
            user=cls.other,
            tipo_usu=Usuario.ARTISTA,
        )

        cls.producer_profile = Usuario.objects.create(
            user=cls.producer,
            tipo_usu=Usuario.PRODUCTOR,
        )

        cls.plan = Suscripcion.objects.create(
            user=cls.producer_profile,
            detalle="Plan Premium",
            descripcion="Servicios musicales",
            beneficios=["Mezcla", "Composicion"],
            precio=15000,
            activo=True,
            duracion_cantidad=1,
            duracion_unidad="meses",
        )

    def setUp(self):

        patcher = patch(
            "app.webpay_reconciliation.reconcile_stale_pending_for_user"
        )

        self.reconcile = patcher.start()
        self.addCleanup(patcher.stop)

    def token(self, buyer=None):

        if buyer is None:
            buyer = self.artist

        return create_quote(
            buyer.pk,
            self.plan,
        )["quote_token"]

    def checkout(self, token):

        return create_pending_webpay_order(
            user=self.artist,
            amount=15000,
            suscripcion=self.plan,
            quote_token=token,
        )

    def assert_no_order(self):

        self.assertFalse(
            WebpayTransaction.objects.exists()
        )

        self.assertFalse(
            self.artist_profile.sus.exists()
        )

    def test_subscription_without_quote_is_rejected(self):

        with self.assertRaisesRegex(
            PaymentStartBlocked,
            "Debes confirmar una cotizacion",
        ):
            create_pending_webpay_order(
                user=self.artist,
                amount=15000,
                suscripcion=self.plan,
            )

        self.reconcile.assert_not_called()
        self.assert_no_order()

    def test_empty_subscription_quote_is_rejected(self):

        with self.assertRaises(QuoteError) as error:
            self.checkout("")

        self.assertEqual(
            error.exception.code,
            "invalid_quote",
        )

        self.assert_no_order()

    def test_valid_quote_creates_original_contract(self):

        order = self.checkout(self.token())

        order.refresh_from_db()

        self.assertEqual(
            order.amount,
            Decimal("15000.00"),
        )

        self.assertEqual(
            order.user_id,
            self.artist.pk,
        )

        self.assertEqual(
            order.suscripcion_id,
            self.plan.pk,
        )

        self.assertEqual(
            order.suscripcion_snapshot,
            {
                "detalle": "Plan Premium",
                "descripcion": "Servicios musicales",
                "beneficios": ["Mezcla", "Composicion"],
                "precio": 15000,
            },
        )

        self.assertEqual(
            order.suscripcion_duracion_cantidad,
            1,
        )

        self.assertEqual(
            order.suscripcion_duracion_unidad,
            "meses",
        )

        self.assertEqual(
            order.status,
            WebpayTransaction.ESTADO_PENDIENTE,
        )

        self.assertIsNone(order.fulfilled_at)

        self.assertFalse(
            self.artist_profile.sus.exists()
        )

    def test_changed_conditions_block_checkout(self):

        cases = (
            ("precio", 25000),
            ("detalle", "Otro plan"),
            ("descripcion", "Otros servicios"),
            ("beneficios", ["Masterizacion"]),
            ("duracion_cantidad", 2),
            ("duracion_unidad", "anios"),
        )

        for field, value in cases:

            with self.subTest(field=field):

                token = self.token()
                original = getattr(self.plan, field)

                Suscripcion.objects.filter(
                    pk=self.plan.pk
                ).update(**{field: value})

                try:

                    with self.assertRaises(QuoteError) as error:

                        self.checkout(token)

                    self.assertEqual(
                        error.exception.code,
                        "quote_changed",
                    )

                    self.assert_no_order()

                finally:

                    Suscripcion.objects.filter(
                        pk=self.plan.pk
                    ).update(**{field: original})

    def test_change_before_lock_is_detected(self):

        token = self.token()

        def change_plan(user_id):

            Suscripcion.objects.filter(
                pk=self.plan.pk
            ).update(
                beneficios=["Condiciones modificadas"]
            )

        self.reconcile.side_effect = change_plan

        with self.assertRaises(QuoteError) as error:

            self.checkout(token)

        self.assertEqual(
            error.exception.code,
            "quote_changed",
        )

        self.assert_no_order()

    def test_other_buyer_quote_is_rejected(self):

        with self.assertRaises(QuoteError) as error:

            self.checkout(
                self.token(self.other)
            )

        self.assertEqual(
            error.exception.code,
            "invalid_quote",
        )

        self.assert_no_order()

    def test_expired_quote_is_rejected(self):

        with patch(
            "django.core.signing.time.time",
            return_value=1000000,
        ):

            token = self.token()

        with patch(
            "django.core.signing.time.time",
            return_value=1000000 + QUOTE_MAX_AGE + 1,
        ):

            with self.assertRaises(QuoteError) as error:

                self.checkout(token)

        self.assertEqual(
            error.exception.code,
            "expired_quote",
        )

        self.assert_no_order()

    def test_tampered_quote_is_rejected(self):

        token = self.token()

        replacement = "A" if token[-1] != "A" else "B"

        with self.assertRaises(QuoteError):

            self.checkout(
                token[:-1] + replacement
            )

        self.assert_no_order()

    def test_unavailable_producer_blocks_checkout(self):

        token = self.token()

        User.objects.filter(
            pk=self.producer.pk
        ).update(is_active=False)

        with self.assertRaises(PaymentStartBlocked):

            self.checkout(token)

        self.assert_no_order()

        User.objects.filter(
            pk=self.producer.pk
        ).update(is_active=True)

        Usuario.objects.filter(
            pk=self.producer_profile.pk
        ).update(
            cuenta_cerrada_en=timezone.now()
        )

        with self.assertRaises(PaymentStartBlocked):

            self.checkout(token)

        self.assert_no_order()

    def test_pending_order_prevents_quote_reuse(self):

        token = self.token()

        self.checkout(token)

        with self.assertRaises(PaymentStartBlocked):

            self.checkout(token)

        self.assertEqual(
            WebpayTransaction.objects.count(),
            1,
        )

    def test_active_membership_prevents_quote_reuse(self):

        token = self.token()

        order = self.checkout(token)

        order.status = (
            WebpayTransaction.ESTADO_AUTORIZADO
        )

        order.fulfilled_at = timezone.now()

        order.save(
            update_fields=[
                "status",
                "fulfilled_at",
            ]
        )

        with self.assertRaises(PaymentStartBlocked):

            self.checkout(token)

        self.assertEqual(
            WebpayTransaction.objects.count(),
            1,
        )

    def test_cart_rejects_subscription_quote(self):

        with self.assertRaises(PaymentStartBlocked):

            create_pending_webpay_order(
                user=self.artist,
                amount=15000,
                cart_snapshot=[],
                quote_token=self.token(),
            )

        self.reconcile.assert_not_called()

        self.assert_no_order()
