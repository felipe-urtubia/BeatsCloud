"""Database and session integration tests for the PayPal API."""

from django.conf import settings
from django.contrib.auth import get_user_model
from django.middleware.csrf import get_token
from django.test import Client, RequestFactory, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .models import PaymentOrder, PaymentAttempt


@override_settings(
    DEBUG=True,
    PAYPAL_SANDBOX_ENABLED=True,
    ALLOWED_HOSTS=["testserver"],
    SECURE_SSL_REDIRECT=False,
)
class PayPalAPIIntegrationTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        User = get_user_model()

        cls.buyer = User.objects.create_user(
            username="ddpb90_integration_buyer",
            password="Local-test-password-123!",
        )

        cls.other = User.objects.create_user(
            username="ddpb90_integration_other",
            password="Local-test-password-456!",
        )

        cls.order = PaymentOrder.objects.create(
            buyer=cls.buyer,
            kind="CART",
            amount_clp=1190,
            currency="CLP",
            status="REVIEW_REQUIRED",
            cart_snapshot=[{
                "venta_id": 1,
                "track_id": 1,
                "precio": 1000,
                "iva": 190,
            }],
        )

        cls.attempt = PaymentAttempt.objects.create(
            order=cls.order,
            provider="PAYPAL",
            environment="TEST",
            merchant_fingerprint="a" * 64,
            currency="USD",
            amount_minor=119,
            provider_reference="TESTORDER90",
            capture_reference="TESTCAPTURE90",
            capture_verified_at=timezone.now(),
            status="CAPTURED",
        )

    def setUp(self):
        self.client = Client(enforce_csrf_checks=True)

        self.status_url = reverse(
            "api_ddpb90_paypal_status",
            kwargs={"order_id": self.order.public_id},
        )

        self.confirm_url = reverse(
            "api_ddpb90_paypal_confirm",
            kwargs={"attempt_id": self.attempt.public_id},
        )

    def authenticate(self, user):
        self.client.force_login(user)

    def csrf_token(self):
        request = RequestFactory().get("/")
        token = get_token(request)
        secret = request.META["CSRF_COOKIE"]

        if settings.CSRF_USE_SESSIONS:
            session = self.client.session
            session["_csrftoken"] = secret
            session.save()
        else:
            self.client.cookies[
                settings.CSRF_COOKIE_NAME
            ] = secret

        return token

    def test_anonymous_cannot_read_order(self):
        response = self.client.get(self.status_url)
        self.assertEqual(response.status_code, 401)

    def test_owner_reads_persisted_order(self):
        self.authenticate(self.buyer)

        response = self.client.get(self.status_url)

        self.assertEqual(response.status_code, 200)

        data = response.json()

        self.assertEqual(
            data["order_id"], str(self.order.public_id)
        )
        self.assertEqual(data["amount_clp"], 1190)
        self.assertEqual(data["currency"], "CLP")
        self.assertEqual(data["status"], "REVIEW_REQUIRED")
        self.assertEqual(data["environment"], "TEST")

    def test_other_buyer_cannot_read_order(self):
        self.authenticate(self.other)

        response = self.client.get(self.status_url)

        self.assertEqual(response.status_code, 404)

    def test_captured_does_not_mean_fulfilled(self):
        self.authenticate(self.buyer)

        response = self.client.get(self.status_url)

        self.assertEqual(response.status_code, 200)

        data = response.json()

        self.assertFalse(data["fulfilled"])
        self.assertEqual(len(data["attempts"]), 1)

        attempt = data["attempts"][0]

        self.assertEqual(
            attempt["attempt_id"], str(self.attempt.public_id)
        )
        self.assertEqual(attempt["status"], "CAPTURED")
        self.assertEqual(attempt["amount_minor"], 119)
        self.assertEqual(attempt["currency"], "USD")
        self.assertFalse(attempt["fulfilled"])

        self.assertNotIn(
            b"TESTCAPTURE90", response.content
        )
        self.assertNotIn(
            b"TESTORDER90", response.content
        )

    def test_real_http_csrf_rejection(self):
        self.authenticate(self.buyer)

        response = self.client.post(
            self.confirm_url,
            data="{}",
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 403)

        self.attempt.refresh_from_db()

        self.assertEqual(
            self.attempt.status, "CAPTURED"
        )

    def test_valid_csrf_reaches_input_validation(self):
        self.authenticate(self.buyer)
        token = self.csrf_token()

        response = self.client.post(
            self.confirm_url,
            data='{"unexpected": true}',
            content_type="application/json",
            HTTP_X_CSRFTOKEN=token,
        )

        self.assertEqual(response.status_code, 400)

        self.attempt.refresh_from_db()

        self.assertEqual(
            self.attempt.status, "CAPTURED"
        )

    @override_settings(PAYPAL_SANDBOX_ENABLED=False)
    def test_disabled_paypal_blocks_real_route(self):
        self.authenticate(self.buyer)

        response = self.client.get(self.status_url)

        self.assertEqual(response.status_code, 503)
