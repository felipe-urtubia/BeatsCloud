"""Sandbox completion through the real Django HTTP stack."""

from unittest.mock import patch

from django.conf import settings
from django.contrib.auth.models import User
from django.middleware.csrf import get_token
from django.test import (
    Client, RequestFactory, TransactionTestCase,
    override_settings,
)
from django.urls import reverse
from django.utils import timezone

from .models import (
    HistorialCompra,
    HistorialVenta,
    Licencia,
    PaymentAttempt,
    PaymentOrder,
    Usuario,
    WebpayTransaction,
)


@override_settings(
    DEBUG=True,
    PAYPAL_SANDBOX_ENABLED=True,
    ALLOWED_HOSTS=["testserver"],
    SECURE_SSL_REDIRECT=False,
)
class PayPalSandboxCompletionAPITests(TransactionTestCase):

    def setUp(self):

        self.buyer = User.objects.create_user(
            username="ddpb90-api-close-buyer"
        )
        Usuario.objects.create(
            user=self.buyer,
            tipo_usu=Usuario.ARTISTA,
        )

        self.other = User.objects.create_user(
            username="ddpb90-api-close-other"
        )
        Usuario.objects.create(
            user=self.other,
            tipo_usu=Usuario.ARTISTA,
        )

        self.order = PaymentOrder.objects.create(
            buyer=self.buyer,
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

        self._attempt = None

        self.client = Client(enforce_csrf_checks=True)


        self.status_url = reverse(
            "api_ddpb90_paypal_status",
            kwargs={"order_id": self.order.public_id},
        )

    def authenticate(self, user=None):
        self.client.force_login(user or self.buyer)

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

    def post(self, url, token):
        return self.client.post(
            url,
            data="{}",
            content_type="application/json",
            HTTP_X_CSRFTOKEN=token,
        )

    def assert_no_delivery(self):
        self.assertFalse(HistorialCompra.objects.exists())
        self.assertFalse(HistorialVenta.objects.exists())
        self.assertFalse(Licencia.objects.exists())
        self.assertFalse(WebpayTransaction.objects.exists())

    def test_complete_and_read_status(self):
        token = self.authenticate()

        response = self.post(self.complete_url, token)

        self.assertEqual(response.status_code, 200)
        data = response.json()

        self.assertEqual(data["status"], "TEST_COMPLETED")
        self.assertTrue(data["test_completed"])
        self.assertFalse(data["fulfilled"])
        self.assertFalse(
            data["commercial_entitlements_granted"]
        )

        self.order.refresh_from_db()

        self.assertEqual(
            self.order.sandbox_completed_attempt_id,
            self.attempt.pk,
        )

        status = self.client.get(self.status_url)

        self.assertEqual(status.status_code, 200)
        self.assertTrue(status.json()["test_completed"])
        self.assertFalse(status.json()["fulfilled"])
        self.assertIsNotNone(status.json()["completed_at"])

        self.assert_no_delivery()

    def test_repeat_completion_is_idempotent(self):
        token = self.authenticate()

        first = self.post(self.complete_url, token)
        second = self.post(self.complete_url, token)

        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(first.json(), second.json())
        self.assert_no_delivery()

    def test_other_buyer_rejected(self):
        token = self.authenticate(self.other)

        response = self.post(self.complete_url, token)

        self.assertEqual(response.status_code, 409)

        self.order.refresh_from_db()
        self.assertEqual(self.order.status, "REVIEW_REQUIRED")

    def test_pending_attempt_rejected(self):

        self._attempt = self.make_attempt("PENDING")

        token = self.authenticate()
        response = self.post(self.complete_url, token)

        self.assertEqual(response.status_code, 409)
        self.assert_no_delivery()

    def test_missing_csrf_rejected(self):
        self.client.force_login(self.buyer)

        response = self.client.post(
            self.complete_url,
            data="{}",
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 403)

    @override_settings(PAYPAL_SANDBOX_ENABLED=False)
    def test_disabled_rejected(self):
        token = self.authenticate()

        response = self.post(self.complete_url, token)

        self.assertEqual(response.status_code, 503)

    @override_settings(DEBUG=False)
    def test_production_rejected(self):
        token = self.authenticate()

        response = self.post(self.complete_url, token)

        self.assertEqual(response.status_code, 503)

    def test_confirm_and_recover_after_completion(self):
        token = self.authenticate()

        response = self.post(self.complete_url, token)
        self.assertEqual(response.status_code, 200)

        with patch(
            "app.paypal_confirmation._client"
        ) as factory:

            provider = (
                factory.return_value.__enter__.return_value
            )

            provider.merchant_fingerprint = "a" * 64

            for operation in ("confirm", "recover"):

                url = reverse(
                    "api_ddpb90_paypal_" + operation,
                    kwargs={
                        "attempt_id": self.attempt.public_id
                    },
                )

                response = self.post(url, token)

                self.assertEqual(response.status_code, 200)
                self.assertEqual(
                    response.json()["status"], "CAPTURED"
                )
                self.assertFalse(
                    response.json()["fulfilled"]
                )

            provider.capture_order.assert_not_called()
            provider.get_order.assert_not_called()

        self.order.refresh_from_db()

        self.assertEqual(
            self.order.status, "TEST_COMPLETED"
        )

        self.assert_no_delivery()


    def make_attempt(self, status='CAPTURED'):
        return PaymentAttempt.objects.create(order=self.order, provider='PAYPAL', environment='TEST', merchant_fingerprint='a' * 64, currency='USD', amount_minor=119, provider_reference='TESTORDERCLOSE90', capture_reference=('TESTCAPTURECLOSE90' if status == 'CAPTURED' else None), capture_verified_at=(timezone.now() if status == 'CAPTURED' else None), status=status)

    @property
    def attempt(self):
        if self._attempt is None:
            self._attempt = self.make_attempt()
        return self._attempt

    @property
    def complete_url(self):
        return reverse('api_ddpb90_paypal_complete', kwargs={'attempt_id': self.attempt.public_id})
