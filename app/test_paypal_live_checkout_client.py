from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch, Mock
from uuid import uuid4
import requests
from django.test import SimpleTestCase, override_settings
from .paypal_client import PayPalError
from .paypal_live_checkout_client import PayPalLiveCheckoutClient, merchant_fingerprint


@override_settings(PAYPAL_LIVE_ENABLED=True, PAYPAL_LIVE_CONFIG_READY=True,
    PAYPAL_LIVE_CHECKOUT_ADAPTER_ENABLED=True, PAYPAL_COMMERCIAL_FULFILLMENT_ENABLED=True,
    PAYPAL_SUBSCRIPTION_ACTIVATION_ENABLED=True, PAYPAL_SANDBOX_ENABLED=False,
    PAYPAL_LIVE_MERCHANT_ID="MERCHANT90", PAYPAL_LIVE_CLIENT_ID="fake-live-client",
    PAYPAL_LIVE_CLIENT_SECRET="fake-live-secret", PAYPAL_LIVE_RETURN_URL="https://example.com/return",
    PAYPAL_LIVE_CANCEL_URL="https://example.com/cancel", PAYPAL_SANDBOX_CLIENT_ID="fake-test-client",
    PAYPAL_SANDBOX_CLIENT_SECRET="fake-test-secret")
class PayPalLiveCheckoutClientTests(SimpleTestCase):
    def setUp(self):
        self.db = self.enterContext(patch("app.paypal_live_checkout_client.connection"))
        self.db.in_atomic_block = False
        self.db.get_autocommit.return_value = True
        self.request = self.enterContext(patch("requests.sessions.Session.request"))
        self.attempt = SimpleNamespace(order=SimpleNamespace(pk=1, kind="CART", currency="CLP",
            amount_clp=3570, status="OPEN"), order_id=1, provider="PAYPAL", environment="LIVE", currency="USD",
            merchant_fingerprint=merchant_fingerprint("MERCHANT90"), public_id=uuid4(), amount_minor=357,
            exchange_rate_clp_per_usd=Decimal("1000"), status="STARTING", provider_reference=None)

    def response(self, payload, status=200):
        return Mock(status_code=status, json=Mock(return_value=payload))

    def reply(self, *payloads):
        seq = []
        for value in payloads:
            seq += [self.response({"access_token":"fake-token", "token_type":"Bearer"}), self.response(value)]
        self.request.side_effect = seq

    def existing(self):
        self.attempt.provider_reference = "ORDER90"
        self.attempt.status = self.attempt.order.status = "REVIEW_REQUIRED"

    def raw(self, state="APPROVED", merchant="MERCHANT90", amount="3.57"):
        ref = str(self.attempt.public_id)
        unit = {"reference_id":ref,"custom_id":ref,"payee":{"merchant_id":merchant},
                "amount":{"currency_code":"USD","value":amount}}
        if state == "COMPLETED":
            unit["payments"] = {"captures":[{"id":"CAP90","status":"COMPLETED","final_capture":True,
                "amount":{"currency_code":"USD","value":amount}}]}
        return {"id":"ORDER90","intent":"CAPTURE","status":state,"purchase_units":[unit]}

    def make_live_client(self):
        return self.enterContext(PayPalLiveCheckoutClient(attempt=self.attempt))

    def test_create_exact_live_terms_once(self):
        self.reply({"id":"ORDER90","status":"PAYER_ACTION_REQUIRED"})
        c = self.make_live_client()
        self.assertEqual(c.create_order()["id"],"ORDER90")
        call = self.request.call_args_list[1]
        self.assertEqual(call.args,("POST","https://api-m.paypal.com/v2/checkout/orders"))
        self.assertFalse(call.kwargs["allow_redirects"])
        self.assertTrue(call.kwargs["verify"])
        self.assertEqual(call.kwargs["headers"]["PayPal-Request-Id"],str(self.attempt.public_id))
        self.assertEqual(call.kwargs["json"]["purchase_units"][0]["amount"],{"currency_code":"USD","value":"3.57"})
        self.assertEqual(self.request.call_args_list[0].kwargs["auth"],("fake-live-client","fake-live-secret"))
        with self.assertRaises(PayPalError): c.create_order()
        self.assertEqual(self.request.call_count,2)

    def test_approval_link_bound_to_persisted_reference(self):
        self.existing(); c=self.make_live_client()
        raw={"id":"ORDER90","status":"CREATED","links":[{"rel":"approve","method":"GET","href":"https://www.paypal.com/checkoutnow?token=ORDER90"}]}
        self.assertEqual(c.approval_url(raw),raw["links"][0]["href"])
        for url in ("https://www.sandbox.paypal.com/checkoutnow?token=ORDER90", "https://www.paypal.com.evil.example/checkoutnow?token=ORDER90", "https://www.paypal.com/checkoutnow?token=OTHER", "https://www.paypal.com/checkoutnow?token=ORDER90&token=OTHER"):
            raw["links"][0]["href"]=url
            with self.assertRaises(PayPalError): c.approval_url(raw)
        self.request.assert_not_called()

    def test_capture_checks_approval_and_completion(self):
        self.existing(); self.reply(self.raw(), {"id":"ORDER90"}, self.raw("COMPLETED"))
        c=self.make_live_client(); self.assertEqual(c.capture_order(),"CAP90")
        self.assertEqual(self.request.call_args_list[3].kwargs["headers"]["PayPal-Request-Id"],"c-"+str(self.attempt.public_id))
        with self.assertRaises(PayPalError): c.capture_order()
        self.assertEqual(self.request.call_count,6)

    def test_not_approved_no_capture(self):
        self.existing(); self.reply(self.raw("CREATED")); c=self.make_live_client()
        with self.assertRaises(PayPalError): c.capture_order()
        self.assertEqual(self.request.call_count,2)

    def test_mismatched_merchant_or_amount(self):
        self.existing()
        for raw in (self.raw(merchant="OTHER"), self.raw(amount="3.58")):
            self.reply(raw)
            with self.assertRaises(PayPalError): self.make_live_client().get_order()

    def test_read_only_recovery_rejects_partial_and_multiple(self):
        self.existing(); c=self.make_live_client(); raw=self.raw("COMPLETED")
        self.reply(raw); self.assertEqual(c.confirmed_capture(c.get_order()),"CAP90")
        cap=raw["purchase_units"][0]["payments"]["captures"][0]; cap["final_capture"]=False
        with self.assertRaises(PayPalError): c.confirmed_capture(raw)
        cap["final_capture"]=True; raw["purchase_units"][0]["payments"]["captures"].append(cap.copy())
        with self.assertRaises(PayPalError): c.confirmed_capture(raw)
        self.assertEqual(self.request.call_count,2)

    def test_timeout_does_not_repeat_on_same_client(self):
        self.existing(); self.request.side_effect=[self.response({"access_token":"fake-token","token_type":"Bearer"}),self.response(self.raw()), self.response({"access_token":"fake-token","token_type":"Bearer"}),requests.Timeout()]
        c=self.make_live_client()
        with self.assertRaises(PayPalError): c.capture_order()
        with self.assertRaises(PayPalError): c.capture_order()
        self.assertEqual(self.request.call_count,4)

    def test_disabled_or_sandbox(self):
        for overrides in ({"PAYPAL_LIVE_ENABLED":False},{"PAYPAL_LIVE_CONFIG_READY":False},{"PAYPAL_LIVE_CHECKOUT_ADAPTER_ENABLED":False},{"PAYPAL_SANDBOX_ENABLED":True},{"PAYPAL_COMMERCIAL_FULFILLMENT_ENABLED":False}):
            with override_settings(**overrides), self.assertRaises(PayPalError): self.make_live_client()
        self.request.assert_not_called()

    def test_subscription_needs_activation_flag(self):
        self.attempt.order.kind="SUBSCRIPTION"
        with override_settings(PAYPAL_SUBSCRIPTION_ACTIVATION_ENABLED=False), self.assertRaises(PayPalError): self.make_live_client()
        self.make_live_client(); self.request.assert_not_called()

    def test_sandbox_attempt_and_incorrect_rate(self):
        self.attempt.environment="TEST"
        with self.assertRaises(PayPalError): self.make_live_client()
        self.attempt.environment="LIVE"; self.attempt.amount_minor=358
        with self.assertRaises(PayPalError): self.make_live_client()
        self.request.assert_not_called()

    def test_requires_autocommit_and_claim(self):
        self.db.in_atomic_block=True
        with self.assertRaises(PayPalError): self.make_live_client()
        self.db.in_atomic_block=False
        c=self.make_live_client()
        with self.assertRaises(PayPalError): c.capture_order()
        self.request.assert_not_called()

    def test_redirect_not_followed(self):
        self.request.return_value=self.response({},302)
        with self.assertRaises(PayPalError): self.make_live_client().create_order()
        self.assertEqual(self.request.call_count,1)
        self.assertFalse(self.request.call_args.kwargs["allow_redirects"])
