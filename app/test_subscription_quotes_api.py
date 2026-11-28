"""Pruebas del endpoint privado de cotizaciones DDPB-62."""

from datetime import timedelta

from django.contrib.auth.models import User
from django.test import RequestFactory, TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Suscripcion, Usuario, WebpayTransaction
from .subscription_payments_api import subscription_quote_api
from .subscription_quotes import verify_quote


class SubscriptionQuoteApiTests(TestCase):

    @classmethod
    def setUpTestData(cls):

        cls.artist = User.objects.create_user(
            username="quote_api_artist"
        )

        cls.other_artist = User.objects.create_user(
            username="quote_api_other_artist"
        )

        cls.producer = User.objects.create_user(
            username="quote_api_producer"
        )

        cls.no_profile = User.objects.create_user(
            username="quote_api_no_profile"
        )

        cls.artist_profile = Usuario.objects.create(
            user=cls.artist,
            tipo_usu=Usuario.ARTISTA,
        )

        Usuario.objects.create(
            user=cls.other_artist,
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
            descripcion="Produccion musical",
            beneficios=["Mezcla", "Composicion"],
            activo=True,
            duracion_cantidad=1,
            duracion_unidad="meses",
        )

    def setUp(self):

        self.url = reverse("api_subscription_quote")

        self.client.force_login(self.artist)

    def get_quote(self, **headers):

        return self.client.get(
            self.url,
            {"subscription_id": self.plan.pk},
            **headers,
        )

    def create_payment(self, fulfilled_at):

        return WebpayTransaction.objects.create(
            user=self.artist,
            suscripcion=self.plan,
            buy_order="QUOTE-API-TEST",
            session_id="QUOTE-API-SESSION",
            amount=15000,
            status=WebpayTransaction.ESTADO_AUTORIZADO,
            fulfilled_at=fulfilled_at,
            suscripcion_duracion_cantidad=1,
            suscripcion_duracion_unidad="meses",
        )

    def direct_request(self, user):

        request = RequestFactory().get(
            self.url,
            {"subscription_id": self.plan.pk},
        )

        request.user = user

        return subscription_quote_api(request)

    def test_valid_quote_without_commercial_writes(self):

        count = WebpayTransaction.objects.count()

        response = self.get_quote()

        self.assertEqual(response.status_code, 200)

        data = response.json()

        self.assertEqual(
            data["owner_id"],
            str(self.artist.pk),
        )

        self.assertEqual(
            data["subscription_id"],
            self.plan.pk,
        )

        self.assertEqual(data["amount_clp"], 15000)
        self.assertEqual(data["currency"], "CLP")
        self.assertEqual(data["duration_count"], 1)
        self.assertEqual(data["duration_unit"], "meses")
        self.assertEqual(data["expires_in"], 600)

        verified = verify_quote(
            data["quote_token"],
            self.artist.pk,
            self.plan,
        )

        self.assertEqual(
            verified["benefits"],
            ["Mezcla", "Composicion"],
        )

        self.assertEqual(
            WebpayTransaction.objects.count(),
            count,
        )

        self.assertFalse(
            self.artist_profile.sus.exists()
        )

        self.plan.refresh_from_db()

        self.assertEqual(self.plan.precio, 15000)

    def test_anonymous_rejected(self):

        self.client.logout()

        response = self.get_quote()

        self.assertEqual(response.status_code, 401)

    def test_producer_rejected(self):

        self.client.force_login(self.producer)

        response = self.get_quote()

        self.assertEqual(response.status_code, 403)

    def test_user_without_profile_rejected(self):

        response = self.direct_request(
            self.no_profile
        )

        self.assertEqual(response.status_code, 403)

    def test_inactive_artist_rejected(self):

        User.objects.filter(
            pk=self.artist.pk
        ).update(is_active=False)

        self.artist.refresh_from_db()

        response = self.direct_request(self.artist)

        self.assertEqual(response.status_code, 403)

    def test_closed_artist_rejected(self):

        Usuario.objects.filter(
            pk=self.artist_profile.pk
        ).update(
            cuenta_cerrada_en=timezone.now()
        )

        response = self.direct_request(self.artist)

        self.assertEqual(response.status_code, 403)

    def test_invalid_subscription_query(self):

        queries = (
            "",
            "?subscription_id=",
            "?subscription_id=0",
            "?subscription_id=-1",
            "?subscription_id=1.5",
            "?subscription_id=true",
            "?subscription_id=2147483648",
            "?subscription_id=999999999999999999",
            "?subscription_id=1&subscription_id=2",
            "?subscription_id=1&amount=15000",
            "?subscription_id=1&buyer_id=99",
        )

        for query in queries:

            with self.subTest(query=query):

                response = self.client.get(
                    self.url + query
                )

                self.assertEqual(
                    response.status_code,
                    400,
                )

    def test_unavailable_plan(self):

        Suscripcion.objects.filter(
            pk=self.plan.pk
        ).update(activo=False)

        response = self.get_quote()

        self.assertEqual(response.status_code, 404)

        response = self.client.get(
            self.url,
            {"subscription_id": 2147483647},
        )

        self.assertEqual(response.status_code, 404)

    def test_unavailable_producer(self):

        User.objects.filter(
            pk=self.producer.pk
        ).update(is_active=False)

        self.assertEqual(
            self.get_quote().status_code,
            404,
        )

        User.objects.filter(
            pk=self.producer.pk
        ).update(is_active=True)

        Usuario.objects.filter(
            pk=self.producer_profile.pk
        ).update(
            cuenta_cerrada_en=timezone.now()
        )

        self.assertEqual(
            self.get_quote().status_code,
            404,
        )

        Usuario.objects.filter(
            pk=self.producer_profile.pk
        ).update(
            cuenta_cerrada_en=None,
            tipo_usu=Usuario.ARTISTA,
        )

        self.assertEqual(
            self.get_quote().status_code,
            404,
        )

    def test_active_membership_blocks_quote(self):

        self.create_payment(timezone.now())

        response = self.get_quote()

        self.assertEqual(response.status_code, 409)

        self.assertEqual(
            response.json()["code"],
            "membership_active",
        )

    def test_expired_membership_allows_quote(self):

        self.create_payment(
            timezone.now() - timedelta(days=40)
        )

        response = self.get_quote()

        self.assertEqual(response.status_code, 200)

    def test_invalid_commercial_conditions(self):

        Suscripcion.objects.filter(
            pk=self.plan.pk
        ).update(precio=0)

        response = self.get_quote()

        self.assertEqual(response.status_code, 409)

        self.assertEqual(
            response.json()["code"],
            "invalid_plan",
        )

    def test_identity_change_rejected(self):

        response = self.get_quote(
            HTTP_X_SUBSCRIPTION_OWNER=str(
                self.other_artist.pk
            )
        )

        self.assertEqual(response.status_code, 409)

        self.assertEqual(
            response.json()["code"],
            "identity_changed",
        )

        response = self.get_quote(
            HTTP_X_SUBSCRIPTION_OWNER=str(
                self.artist.pk
            )
        )

        self.assertEqual(response.status_code, 200)

    def test_private_no_cache_and_method_protection(self):

        response = self.get_quote()

        self.assertEqual(response.status_code, 200)

        cache = response.headers.get(
            "Cache-Control", ""
        )

        self.assertIn("no-store", cache)
        self.assertIn("private", cache)

        vary = response.headers.get("Vary", "").lower()

        self.assertIn("cookie", vary)
        self.assertIn("x-subscription-owner", vary)

        response = self.client.post(self.url)

        self.assertEqual(response.status_code, 405)
        self.assertIn("GET", response.headers["Allow"])

        self.assertFalse(
            WebpayTransaction.objects.exists()
        )
