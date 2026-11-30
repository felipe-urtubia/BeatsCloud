"""Checkout tradicional protegido DDPB-62."""

from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Suscripcion, Usuario, WebpayTransaction
from .subscription_quotes import (
    QUOTE_MAX_AGE,
    create_quote,
    verify_quote,
)


class SubscriptionLegacyCheckoutTests(TestCase):

    @classmethod
    def setUpTestData(cls):

        cls.artist = User.objects.create_user(
            username="legacy_checkout_artist"
        )

        cls.other = User.objects.create_user(
            username="legacy_checkout_other"
        )

        cls.producer = User.objects.create_user(
            username="legacy_checkout_producer"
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

        self.url = reverse(
            "realizar_pago",
            kwargs={"suscripcion_id": self.plan.pk},
        )

        self.client.force_login(self.artist)

        provider = patch("app.views.Transaction")
        self.provider = provider.start()
        self.addCleanup(provider.stop)

        self.provider.return_value.create.return_value = {
            "url": (
                "https://webpay3gint.transbank.cl"
                "/webpayserver/initTransaction"
            ),
            "token": "simulated-legacy-token",
        }

        reconcile = patch(
            "app.webpay_reconciliation."
            "reconcile_stale_pending_for_user"
        )

        self.reconcile = reconcile.start()
        self.addCleanup(reconcile.stop)

    def token(self, buyer=None):

        buyer = self.artist if buyer is None else buyer

        return create_quote(
            buyer.pk,
            self.plan,
        )["quote_token"]

    def payload(self, token=None):

        return {
            "quote_token": (
                self.token() if token is None else token
            ),
            "accept_terms": "yes",
        }

    def assert_no_order(self):

        self.provider.assert_not_called()

        self.assertFalse(
            WebpayTransaction.objects.exists()
        )

        self.assertFalse(
            self.artist_profile.sus.exists()
        )

    def test_get_displays_signed_contract(self):

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)

        self.assertTemplateUsed(
            response,
            "app/suscripcion.html",
        )

        quote = response.context["quote"]

        verified = verify_quote(
            quote["quote_token"],
            self.artist.pk,
            self.plan,
        )

        self.assertEqual(verified["amount_clp"], 15000)

        self.assertContains(response, "Mezcla")
        self.assertContains(response, "Composicion")
        self.assertContains(response, "Servicios musicales")
        self.assertContains(response, 'name="quote_token"')
        self.assertContains(response, 'name="accept_terms"')
        self.assertContains(response, quote["quote_token"])

        self.assertIn(
            "no-store",
            response.headers["Cache-Control"],
        )

        self.assert_no_order()

    def _accept_test_policy(self):
        from .models import SubscriptionPenaltyPolicyAcceptance
        from .subscription_penalty_policy import current_policy

        policy = current_policy()
        return SubscriptionPenaltyPolicyAcceptance.objects.create(
            producer=self.producer_profile, version=policy["version"],
            digest=policy["digest"], policy_text=policy["text"],
            fine_amount_clp=policy["fine_amount_clp"],
        )

    def test_policy_visible_and_escaped_before_payment(self):
        policy = {"version": "checkout-test-v1", "text": "Condiciones ficticias <script>alert(1)</script>.", "fine_amount_clp": 1234}
        with self.settings(SUBSCRIPTION_PENALTY_POLICY=policy):
            self._accept_test_policy()
            response = self.client.get(self.url)
            self.assertContains(response, "checkout-test-v1")
            self.assertContains(response, "&lt;script&gt;alert(1)&lt;/script&gt;")
            self.assertNotContains(response, "<script>alert(1)</script>")
            self.assertContains(response, "1234 CLP")
            self.assertContains(response, "100% del pago original")
            self.assertContains(response, "condiciones de responsabilidad y devolucion")
            self.assert_no_order()

    def test_policy_requires_existing_checkout_acceptance(self):
        policy = {"version": "checkout-test-v1", "text": "Condiciones ficticias de responsabilidad.", "fine_amount_clp": 1234}
        with self.settings(SUBSCRIPTION_PENALTY_POLICY=policy):
            self._accept_test_policy()
            response = self.client.post(self.url, {"quote_token": self.token()})
            self.assertEqual(response.status_code, 400)
            self.assert_no_order()
            quote = create_quote(self.artist.pk, self.plan)
            response = self.client.post(self.url, {**self.payload(quote["quote_token"]), "policy_acceptance_digest": quote["penalty_policy"]["digest"]})
            self.assertEqual(response.status_code, 200)
            snapshot = WebpayTransaction.objects.get().suscripcion_snapshot
            self.assertEqual(snapshot["penalty_policy"]["fine_amount_clp"], 1234)
            self.assertEqual(snapshot["artist_policy_acceptance"]["digest"], quote["penalty_policy"]["digest"])
            self.assertEqual(snapshot["artist_policy_acceptance"]["buyer_id"], self.artist.pk)

    def test_policy_requires_specific_digest(self):
        policy = {"version": "checkout-test-v1", "text": "Condiciones ficticias de responsabilidad.", "fine_amount_clp": 1234}
        with self.settings(SUBSCRIPTION_PENALTY_POLICY=policy):
            self._accept_test_policy()
            quote = create_quote(self.artist.pk, self.plan)
            page = self.client.get(self.url)
            self.assertContains(page, 'name="policy_acceptance_digest"')
            self.assertContains(page, quote["penalty_policy"]["digest"])
            for extra in ({}, {"policy_acceptance_digest": "0" * 64}):
                response = self.client.post(self.url, {**self.payload(quote["quote_token"]), **extra})
                self.assertEqual(response.status_code, 400)
                self.assert_no_order()

    def test_disabled_policy_not_displayed(self):
        with self.settings(SUBSCRIPTION_PENALTY_POLICY=None):
            response = self.client.get(self.url)
            self.assertEqual(response.status_code, 200)
            self.assertNotContains(response, 'aria-label="Condiciones de responsabilidad"')
            self.assert_no_order()

    def test_missing_quote_rejected(self):

        response = self.client.post(
            self.url,
            {"accept_terms": "yes"},
        )

        self.assertEqual(response.status_code, 400)
        self.assert_no_order()

    def test_missing_acceptance_rejected(self):

        response = self.client.post(
            self.url,
            {"quote_token": self.token()},
        )

        self.assertEqual(response.status_code, 400)
        self.assert_no_order()

    def test_tampered_quote_rejected(self):

        token = self.token()

        replacement = "A" if token[-1] != "A" else "B"

        response = self.client.post(
            self.url,
            self.payload(token[:-1] + replacement),
        )

        self.assertEqual(response.status_code, 400)
        self.assert_no_order()

    def test_other_buyer_rejected(self):

        response = self.client.post(
            self.url,
            self.payload(self.token(self.other)),
        )

        self.assertEqual(response.status_code, 400)
        self.assert_no_order()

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
            response = self.client.post(
                self.url,
                self.payload(token),
            )

        self.assertEqual(response.status_code, 409)
        self.assert_no_order()

    def test_changed_conditions_require_confirmation(self):

        payload = self.payload()

        Suscripcion.objects.filter(
            pk=self.plan.pk
        ).update(
            precio=25000,
            beneficios=["Masterizacion"],
        )

        response = self.client.post(
            self.url,
            payload,
        )

        self.assertEqual(response.status_code, 409)
        self.assert_no_order()

    def test_changed_conditions_before_lock_rejected(self):

        def change_plan(user_id):

            Suscripcion.objects.filter(
                pk=self.plan.pk
            ).update(
                beneficios=["Masterizacion"]
            )

        self.reconcile.side_effect = change_plan

        response = self.client.post(
            self.url,
            self.payload(),
        )

        self.assertEqual(response.status_code, 409)

        self.reconcile.assert_called_once()
        self.assert_no_order()

    def test_valid_checkout_creates_pending_order(self):

        response = self.client.post(
            self.url,
            self.payload(),
        )

        self.assertEqual(response.status_code, 200)

        self.assertTemplateUsed(
            response,
            "app/pago.html",
        )

        order = WebpayTransaction.objects.get()

        self.assertEqual(order.user_id, self.artist.pk)
        self.assertEqual(order.suscripcion_id, self.plan.pk)
        self.assertEqual(order.amount, Decimal("15000.00"))
        self.assertEqual(order.suscripcion_snapshot["precio"], 15000)

        self.assertEqual(
            order.status,
            WebpayTransaction.ESTADO_PENDIENTE,
        )

        self.assertIsNone(order.fulfilled_at)

        self.assertEqual(
            order.webpay_token,
            "simulated-legacy-token",
        )

        self.provider.return_value.create.assert_called_once()

        self.assertFalse(
            self.artist_profile.sus.exists()
        )

    def test_closed_account_rejected(self):

        from django.conf import settings
        from django.contrib.auth.views import redirect_to_login
        from django.shortcuts import resolve_url

        payload = self.payload()

        Usuario.objects.filter(
            pk=self.artist_profile.pk
        ).update(
            cuenta_cerrada_en=timezone.now()
        )

        response = self.client.post(
            self.url,
            payload,
        )

        expected_redirect = redirect_to_login(
            self.url,
            resolve_url(settings.LOGIN_URL),
        ).url

        self.assertEqual(response.status_code, 302)

        self.assertRedirects(
            response,
            expected_redirect,
            fetch_redirect_response=False,
        )

        self.reconcile.assert_not_called()
        self.assert_no_order()

    def test_closed_account_rejected_by_view_directly(self):

        from django.test import RequestFactory
        from .views import realizar_pago

        payload = self.payload()

        Usuario.objects.filter(
            pk=self.artist_profile.pk
        ).update(
            cuenta_cerrada_en=timezone.now()
        )

        request = RequestFactory().post(
            self.url,
            payload,
        )

        # Simular una identidad ya autenticada para comprobar
        # la defensa interna de la vista de forma independiente.
        request.user = self.artist

        # Exclusivamente para esta prueba aislada.
        # CSRF se comprueba en su propia prueba permanente.
        request._dont_enforce_csrf_checks = True

        response = realizar_pago(
            request,
            suscripcion_id=self.plan.pk,
        )

        self.assertEqual(response.status_code, 403)

        self.reconcile.assert_not_called()
        self.assert_no_order()

    def test_csrf_required(self):

        client = Client(enforce_csrf_checks=True)
        client.force_login(self.artist)

        response = client.post(
            self.url,
            self.payload(),
        )

        self.assertEqual(response.status_code, 403)
        self.assert_no_order()

    def test_provider_failure_preserves_pending_order(self):

        self.provider.return_value.create.side_effect = (
            RuntimeError("SIMULATED_PRIVATE_ERROR")
        )

        response = self.client.post(
            self.url,
            self.payload(),
        )

        self.assertEqual(response.status_code, 502)

        self.assertNotContains(
            response,
            "SIMULATED_PRIVATE_ERROR",
            status_code=502,
        )

        order = WebpayTransaction.objects.get()

        self.assertEqual(
            order.status,
            WebpayTransaction.ESTADO_PENDIENTE,
        )

        self.assertIsNone(order.fulfilled_at)

        self.assertFalse(
            self.artist_profile.sus.exists()
        )
