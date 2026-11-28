"""Integracion API checkout DDPB-62."""

import json
from datetime import date
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import Client, TestCase
from django.urls import reverse

from .models import (
    Genero_Musical,
    Suscripcion,
    Track,
    Usuario,
    Venta,
    WebpayTransaction,
)

from .subscription_quotes import (
    QUOTE_MAX_AGE,
    create_quote,
)


class SubscriptionCheckoutApiTests(TestCase):

    @classmethod
    def setUpTestData(cls):

        cls.artist = User.objects.create_user(
            username="checkout_api_artist"
        )

        cls.other = User.objects.create_user(
            username="checkout_api_other"
        )

        cls.producer = User.objects.create_user(
            username="checkout_api_producer"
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
            precio=15000,
            descripcion="Servicios musicales",
            beneficios=["Mezcla"],
            activo=True,
            duracion_cantidad=1,
            duracion_unidad="meses",
        )

    def setUp(self):

        self.url = reverse("api_pago")
        self.client.force_login(self.artist)

        provider = patch("app.api_shim._webpay_tx")
        self.provider = provider.start()
        self.addCleanup(provider.stop)

        self.provider.return_value.create.return_value = {
            "url": (
                "https://webpay3gint.transbank.cl"
                "/webpayserver/initTransaction"
            ),
            "token": "simulated-checkout-token",
        }

        reconcile = patch(
            "app.webpay_reconciliation."
            "reconcile_stale_pending_for_user"
        )

        self.reconcile = reconcile.start()
        self.addCleanup(reconcile.stop)

    def token(self, buyer=None):

        buyer = buyer if buyer is not None else self.artist

        return create_quote(
            buyer.pk,
            self.plan,
        )["quote_token"]

    def payload(self, token=None):

        return {
            "subscription_id": self.plan.pk,
            "quote_token": (
                self.token() if token is None else token
            ),
        }

    def post(self, payload, **headers):

        return self.client.post(
            self.url,
            json.dumps(payload),
            content_type="application/json",
            **headers,
        )

    def assert_rejected(self, response, status, code=None):

        self.assertEqual(response.status_code, status)

        if code is not None:
            self.assertEqual(response.json()["code"], code)

        self.provider.assert_not_called()

        self.assertFalse(
            WebpayTransaction.objects.exists()
        )

        self.assertFalse(
            self.artist_profile.sus.exists()
        )

    def add_cart_track(self):

        genre = Genero_Musical.objects.create(
            descripcion="Genero checkout DDPB62"
        )

        track = Track.objects.create(
            nombre_track="Track checkout DDPB62",
            precio=1000,
            usuario=self.producer_profile,
            genero=genre,
            media_status="ready",
        )

        return Venta.objects.create(
            detalle="Compra de prueba",
            fecha=date.today(),
            precio=1000,
            iva=190,
            precio_total=1190,
            usuario_id=self.artist_profile,
            track=track,
        )

    def test_valid_checkout_creates_pending_order(self):

        response = self.post(self.payload())

        self.assertEqual(response.status_code, 200)

        order = WebpayTransaction.objects.get()

        self.assertEqual(order.user_id, self.artist.pk)
        self.assertEqual(order.suscripcion_id, self.plan.pk)
        self.assertEqual(order.amount, Decimal("15000.00"))
        self.assertEqual(order.suscripcion_snapshot["precio"], 15000)
        self.assertEqual(order.suscripcion_snapshot["beneficios"], ["Mezcla"])
        self.assertEqual(order.status, WebpayTransaction.ESTADO_PENDIENTE)
        self.assertIsNone(order.fulfilled_at)

        self.provider.return_value.create.assert_called_once()

        args = self.provider.return_value.create.call_args.args

        self.assertEqual(args[:3], (
            order.buy_order, order.session_id, 15000,
        ))

        self.assertIn("/pago/exito/?spa=1", args[3])

        self.assertEqual(response.json()["buy_order"], order.buy_order)
        self.assertIn("no-store", response.headers["Cache-Control"])

        self.assertFalse(self.artist_profile.sus.exists())

    def test_missing_quote_rejected(self):

        response = self.post({
            "subscription_id": self.plan.pk,
        })

        self.assert_rejected(
            response, 400, "quote_required"
        )

        self.reconcile.assert_not_called()

    def test_invalid_json_cannot_start_cart_payment(self):

        self.add_cart_track()

        for raw in (
            b"{",
            b"null",
            b'{"subscription_id":null}',
            b'{"amount":1}',
            b'{"subscription_id":1,"subscription_id":2}',
        ):

            with self.subTest(raw=raw):

                response = self.client.generic(
                    "POST",
                    self.url,
                    data=raw,
                    content_type="application/json",
                )

                self.assert_rejected(response, 400)

        self.reconcile.assert_not_called()

        self.assertEqual(Venta.objects.count(), 1)

    def test_tampered_quote_rejected_before_checkout(self):

        token = self.token()

        replacement = "A" if token[-1] != "A" else "B"

        response = self.post(
            self.payload(token[:-1] + replacement)
        )

        self.assert_rejected(
            response, 400, "invalid_quote"
        )

        self.reconcile.assert_not_called()

    def test_other_buyer_quote_rejected(self):

        response = self.post(
            self.payload(self.token(self.other))
        )

        self.assert_rejected(
            response, 400, "invalid_quote"
        )

    def test_expired_quote_rejected(self):

        with patch(
            "django.core.signing.time.time",
            return_value=1000000,
        ):
            token = self.token()

        with patch(
            "django.core.signing.time.time",
            return_value=1000000 + QUOTE_MAX_AGE + 1,
        ):
            response = self.post(self.payload(token))

        self.assert_rejected(
            response, 409, "expired_quote"
        )

    def test_changed_conditions_rejected_before_checkout(self):

        payload = self.payload()

        Suscripcion.objects.filter(
            pk=self.plan.pk
        ).update(precio=25000)

        response = self.post(payload)

        self.assert_rejected(
            response, 409, "quote_changed"
        )

        self.reconcile.assert_not_called()

    def test_changed_conditions_before_lock_rejected(self):

        def change_plan(user_id):

            Suscripcion.objects.filter(
                pk=self.plan.pk
            ).update(beneficios=["Masterizacion"])

        self.reconcile.side_effect = change_plan

        response = self.post(self.payload())

        self.assert_rejected(
            response, 409, "quote_changed"
        )

        self.reconcile.assert_called_once()

    def test_pending_order_blocks_repeated_checkout(self):

        payload = self.payload()

        self.assertEqual(
            self.post(payload).status_code,
            200,
        )

        self.assertEqual(
            self.post(payload).status_code,
            409,
        )

        self.assertEqual(
            WebpayTransaction.objects.count(),
            1,
        )

        self.provider.return_value.create.assert_called_once()

    def test_account_switch_header_rejected(self):

        response = self.post(
            self.payload(),
            HTTP_X_SUBSCRIPTION_OWNER=str(self.other.pk),
        )

        self.assert_rejected(
            response, 409, "identity_changed"
        )

    def test_anonymous_and_producer_rejected(self):

        payload = self.payload()

        self.client.logout()

        self.assert_rejected(
            self.post(payload), 401
        )

        self.client.force_login(self.producer)

        self.assert_rejected(
            self.post(payload), 403
        )

    def test_csrf_required_for_checkout(self):

        client = Client(enforce_csrf_checks=True)
        client.force_login(self.artist)

        response = client.post(
            self.url,
            json.dumps(self.payload()),
            content_type="application/json",
        )

        self.assert_rejected(response, 403)

    def test_empty_body_preserves_cart_checkout(self):

        venta = self.add_cart_track()

        response = self.client.generic(
            "POST",
            self.url,
            data=b"",
            content_type="",
        )

        self.assertEqual(response.status_code, 200)

        order = WebpayTransaction.objects.get()

        self.assertIsNone(order.suscripcion_id)
        self.assertEqual(order.amount, Decimal("1190.00"))

        self.assertEqual(
            order.cart_snapshot,
            [{
                "venta_id": venta.pk,
                "track_id": venta.track_id,
                "precio": 1000,
                "iva": 190,
            }],
        )

        self.provider.return_value.create.assert_called_once()

        self.assertIn(
            "/pago/exito-carrito/?spa=1",
            self.provider.return_value.create.call_args.args[3],
        )

    def test_empty_json_preserves_cart_checkout(self):

        self.add_cart_track()

        response = self.post({})

        self.assertEqual(response.status_code, 200)

        self.assertIsNone(
            WebpayTransaction.objects.get().suscripcion_id
        )

        self.provider.return_value.create.assert_called_once()
