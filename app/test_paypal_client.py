from unittest.mock import Mock, patch

import requests
from django.test import SimpleTestCase

from .paypal_client import PayPalError, PayPalSandboxClient, BASE_URL, usd_value


class PayPalSandboxClientTests(SimpleTestCase):
    def setUp(self):
        self.client_api = PayPalSandboxClient(client_id="fake-id", client_secret="fake-secret", merchant_id="MERCHANT123")
        self.addCleanup(self.client_api.close)
        self.request = self.enterContext(patch.object(self.client_api._session, "request"))
        self.token = self.response(200, {"access_token": "fake-token", "token_type": "Bearer"})

    def response(self, status, data):
        response = Mock(status_code=status)
        response.json.return_value = data
        return response

    def create(self, **changes):
        args = dict(reference="order-123", amount_minor=125, return_url="https://example.com/return", cancel_url="https://example.com/cancel", request_id="create-123")
        args.update(changes)
        return self.client_api.create_order(**args)

    def test_oauth(self):
        self.request.return_value = self.token
        self.assertEqual(self.client_api.authenticate(), "fake-token")
        self.request.assert_called_once_with("POST", BASE_URL + "/v1/oauth2/token", timeout=(5, 25), allow_redirects=False, auth=("fake-id", "fake-secret"), data={"grant_type": "client_credentials"}, headers={"Accept": "application/json", "Content-Type": "application/x-www-form-urlencoded"})

    def test_create(self):
        self.request.side_effect = [self.token, self.response(201, {"id": "PP123", "status": "CREATED"})]
        self.assertEqual(self.create()["id"], "PP123")
        call = self.request.call_args
        self.assertEqual(call.args, ("POST", BASE_URL + "/v2/checkout/orders"))
        self.assertEqual(call.kwargs["headers"]["PayPal-Request-Id"], "create-123")
        self.assertEqual(call.kwargs["headers"]["Authorization"], "Bearer fake-token")
        unit = call.kwargs["json"]["purchase_units"][0]
        self.assertEqual(unit["amount"], {"currency_code": "USD", "value": "1.25"})
        self.assertEqual(unit["payee"], {"merchant_id": "MERCHANT123"})
        self.assertEqual(unit["custom_id"], "order-123")
        self.assertEqual(call.kwargs["json"]["payment_source"]["paypal"]["experience_context"]["shipping_preference"], "NO_SHIPPING")

    def test_get(self):
        self.request.side_effect = [self.token, self.response(200, {"id": "PP123"})]
        self.assertEqual(self.client_api.get_order("PP123")["id"], "PP123")
        self.assertEqual(self.request.call_args.args, ("GET", BASE_URL + "/v2/checkout/orders/PP123"))

    def test_capture(self):
        self.request.side_effect = [self.token, self.response(201, {"id": "PP123", "status": "COMPLETED"})]
        self.assertEqual(self.client_api.capture_order(order_id="PP123", request_id="capture-123")["status"], "COMPLETED")
        self.assertEqual(self.request.call_args.args, ("POST", BASE_URL + "/v2/checkout/orders/PP123/capture"))
        self.assertEqual(self.request.call_args.kwargs["headers"]["PayPal-Request-Id"], "capture-123")

    def test_amounts(self):
        self.assertEqual(usd_value(1), "0.01")
        self.assertEqual(usd_value(100), "1.00")
        for value in (0, -1, True, 1.0, "125", 100_000_000_000):
            with self.assertRaises(PayPalError):
                self.create(amount_minor=value)
        self.request.assert_not_called()

    def test_bad_urls(self):
        for url in ("http://example.com", "https://user@example.com", "https://example.com/#a", "https://example.com:123", "https://example.com\\evil", "https://example.com/\n"):
            with self.assertRaises(PayPalError):
                self.create(return_url=url)
        self.request.assert_not_called()

    def test_bad_ids(self):
        for value in ("../bad", "a/b", "", "https://other.test", None):
            with self.assertRaises(PayPalError):
                self.client_api.get_order(value)
        with self.assertRaises(PayPalError):
            self.create(request_id="x" * 39)
        self.request.assert_not_called()

    def test_credentials(self):
        with self.assertRaises(PayPalError):
            PayPalSandboxClient(client_id="", client_secret="fake", merchant_id="123")
        self.assertFalse(self.client_api._session.trust_env)
        self.assertEqual(len(self.client_api.merchant_fingerprint), 64)

    def test_oauth_bad_token(self):
        for data in ({}, {"access_token": "bad\nvalue", "token_type": "Bearer"}, {"access_token": "fake", "token_type": "Basic"}):
            self.request.return_value = self.response(200, data)
            with self.assertRaises(PayPalError):
                self.client_api.authenticate()

    def test_http_failure_no_retry(self):
        self.request.side_effect = [self.token, self.response(500, {"secret": "private"})]
        with self.assertRaises(PayPalError) as ctx:
            self.create()
        self.assertNotIn("private", str(ctx.exception))
        self.assertEqual(self.request.call_count, 2)

    def test_timeout_no_retry(self):
        self.request.side_effect = [self.token, requests.Timeout("private")]
        with self.assertRaises(PayPalError) as ctx:
            self.create()
        self.assertNotIn("private", str(ctx.exception))
        self.assertEqual(self.request.call_count, 2)

    def test_redirect_rejected(self):
        self.request.return_value = self.response(302, {})
        with self.assertRaises(PayPalError):
            self.client_api.authenticate()
        self.assertFalse(self.request.call_args.kwargs["allow_redirects"])

    def test_wrong_order_identity(self):
        self.request.side_effect = [self.token, self.response(200, {"id": "OTHER"})]
        with self.assertRaises(PayPalError):
            self.client_api.get_order("PP123")

    def test_non_object(self):
        self.request.side_effect = [self.token, self.response(201, [])]
        with self.assertRaises(PayPalError):
            self.create()

    def test_capture_wrong_id(self):
        self.request.side_effect = [self.token, self.response(201, {"id": "OTHER"})]
        with self.assertRaises(PayPalError):
            self.client_api.capture_order(order_id="PP123", request_id="capture-123")
