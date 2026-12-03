from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Suscripcion, Usuario, WebpayTransaction
from .subscription_quotes import QuoteError, create_quote, verify_quote
from .webpay_checkout_guard import create_pending_webpay_order


class SubscriptionPriceIntegrationTests(TestCase):
    def setUp(self):
        self.producer = User.objects.create_user(username="ddpb59_producer")
        self.artist = User.objects.create_user(username="ddpb59_artist")
        self.other = User.objects.create_user(username="ddpb59_other")
        self.profile = Usuario.objects.create(user=self.producer, tipo_usu=Usuario.PRODUCTOR)
        Usuario.objects.create(user=self.artist, tipo_usu=Usuario.ARTISTA)
        Usuario.objects.create(user=self.other, tipo_usu=Usuario.PRODUCTOR)
        self.plan = Suscripcion.objects.create(user=self.profile, detalle="DDPB59", precio=45000)
        self.url = "/api/suscripciones/"
        self.detail = f"{self.url}{self.plan.pk}/"

    def test_create_boundary_prices_and_public_projection(self):
        self.client.force_login(self.producer)
        for value in (1, 249999, 250000):
            with self.subTest(price=value):
                response = self.client.post(self.url, {"detalle": "Plan limite", "precio": value}, content_type="application/json")
                self.assertEqual(response.status_code, 201, response.content)
                pk = response.json()["id_sus"]
                self.assertEqual(Suscripcion.objects.get(pk=pk).precio, value)
                self.assertEqual(response.json()["precio"], value)
        self.client.force_login(self.artist)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(any(row["precio"] == 250000 and row["detalle"] == "Plan limite" for row in response.json()))

    def test_invalid_create_does_not_persist(self):
        self.client.force_login(self.producer)
        count = Suscripcion.objects.count()
        for value in (None, "", 0, -1, 250001, 99999999, 1.5, True, "250.000"):
            with self.subTest(price=value):
                response = self.client.post(self.url, {"detalle": "Invalido", "precio": value}, content_type="application/json")
                self.assertEqual(response.status_code, 400, response.content)
                self.assertIn("250.000", response.content.decode())
        self.assertEqual(Suscripcion.objects.count(), count)

    def test_update_at_limit_and_invalid_update_is_atomic(self):
        self.client.force_login(self.producer)
        response = self.client.patch(self.detail, {"precio": 250000}, content_type="application/json")
        self.assertEqual(response.status_code, 200, response.content)
        for value in (0, -1, 250001, "", None, 1.5, True):
            with self.subTest(price=value):
                response = self.client.patch(self.detail, {"precio": value, "detalle": "No guardar"}, content_type="application/json")
                self.assertEqual(response.status_code, 400, response.content)
                self.plan.refresh_from_db()
                self.assertEqual(self.plan.precio, 250000)
                self.assertEqual(self.plan.detalle, "DDPB59")

    def test_roles_and_ownership(self):
        for user, expected in ((self.artist, 403), (self.other, 404)):
            self.client.force_login(user)
            response = self.client.patch(self.detail, {"precio": 250000}, content_type="application/json")
            self.assertEqual(response.status_code, expected)
        self.client.force_login(self.artist)
        response = self.client.post(self.url, {"detalle": "No permitido", "precio": 250000}, content_type="application/json")
        self.assertEqual(response.status_code, 403)
        self.client.logout()
        response = self.client.post(self.url, {"detalle": "No permitido", "precio": 250000}, content_type="application/json")
        self.assertEqual(response.status_code, 401)
        self.plan.refresh_from_db()
        self.assertEqual(self.plan.precio, 45000)

    def test_legacy_form_enforces_same_limit(self):
        self.client.force_login(self.producer)
        url = reverse("ingresar_suscripcion")
        response = self.client.post(url, {"detalle": "Legacy invalido", "precio": "250001"})
        self.assertEqual(response.status_code, 400, response.content)
        self.assertFalse(Suscripcion.objects.filter(detalle="Legacy invalido").exists())
        response = self.client.post(url, {"detalle": "Legacy valido", "precio": "250000"})
        self.assertEqual(response.status_code, 302, response.content)
        self.assertEqual(Suscripcion.objects.get(detalle="Legacy valido").precio, 250000)

    def test_quote_exact_limit_and_old_quote_invalid_after_price_edit(self):
        quote = create_quote(self.artist.pk, self.plan)
        self.assertEqual(quote["amount_clp"], 45000)
        self.client.force_login(self.producer)
        response = self.client.patch(self.detail, {"precio": 250000}, content_type="application/json")
        self.assertEqual(response.status_code, 200)
        self.plan.refresh_from_db()
        with self.assertRaises(QuoteError) as caught:
            verify_quote(quote["quote_token"], self.artist.pk, self.plan)
        self.assertEqual(caught.exception.code, "quote_changed")
        quote = create_quote(self.artist.pk, self.plan)
        self.assertEqual(verify_quote(quote["quote_token"], self.artist.pk, self.plan)["amount_clp"], 250000)

    def test_preexisting_overlimit_plan_cannot_be_quoted(self):
        # A legacy row is simulated without modifying any real data.
        self.plan.precio = 250001
        self.plan.save(update_fields=["precio"])
        with self.assertRaises(QuoteError) as caught:
            create_quote(self.artist.pk, self.plan)
        self.assertEqual(caught.exception.code, "invalid_plan")
        self.plan.refresh_from_db()
        self.assertEqual(self.plan.precio, 250001)

    @patch("app.webpay_reconciliation.reconcile_stale_pending_for_user")
    def test_existing_webpay_snapshot_preserves_original_price(self, reconcile):
        quote = create_quote(self.artist.pk, self.plan)
        order = create_pending_webpay_order(user=self.artist, amount=45000, suscripcion=self.plan, quote_token=quote["quote_token"])
        order.status = WebpayTransaction.ESTADO_AUTORIZADO
        order.fulfilled_at = timezone.now()
        order.save(update_fields=["status", "fulfilled_at"])
        self.client.force_login(self.producer)
        response = self.client.patch(self.detail, {"precio": 250000}, content_type="application/json")
        self.assertEqual(response.status_code, 200)
        order.refresh_from_db()
        self.assertEqual(order.amount, 45000)
        self.assertEqual(order.suscripcion_snapshot["precio"], 45000)
        self.plan.refresh_from_db()
        self.assertEqual(self.plan.precio, 250000)
