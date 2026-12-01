from types import SimpleNamespace as NS
from uuid import uuid4
from unittest.mock import patch, Mock
from django.test import SimpleTestCase, override_settings
from .paypal_subscription_fine_gateway import PayPalSubscriptionFineGateway, FineGatewayError, merchant_fingerprint, BASE

@override_settings(PAYPAL_LIVE_FINE_ADAPTER_ENABLED=True, PAYPAL_SANDBOX_ENABLED=False,
    PAYPAL_SUBSCRIPTION_FINE_RESERVATION_ENABLED=True, PAYPAL_SUBSCRIPTION_FINE_QUOTE_ENABLED=True,
    PAYPAL_SUBSCRIPTION_FINE_ORDER_ENABLED=True, PAYPAL_SUBSCRIPTION_FINE_CAPTURE_ENABLED=True)
class PayPalFineGatewayTests(SimpleTestCase):
    def setUp(self):
        fp = merchant_fingerprint("MERCHANT90")
        cap = NS(pk=1, provider="PAYPAL", environment="LIVE", status="CAPTURED", merchant_fingerprint=fp, order_id=2)
        orig = NS(pk=2, kind="SUBSCRIPTION", status="FULFILLED", commercial_fulfilled_attempt=cap, commercial_fulfilled_attempt_id=1)
        res = NS(request_id=uuid4(), amount_clp=5000, obligation=NS(order=orig, fine_amount_clp=5000))
        self.intent = NS(reservation=res, amount_clp=5000, amount_minor=500, currency="USD")
        self.terms = dict(custom_id="fine-"+res.request_id.hex, amount_minor=500, currency="USD", merchant_fingerprint=fp, environment="LIVE")
        p = patch("app.paypal_subscription_fine_gateway.connection", NS(in_atomic_block=False, get_autocommit=lambda: True))
        p.start(); self.addCleanup(p.stop)

    def gateway(self):
        g=PayPalSubscriptionFineGateway(intent=self.intent, client_id="client", client_secret="secret", merchant_id="MERCHANT90", return_url="https://example.com/return", cancel_url="https://example.com/cancel")
        self.addCleanup(g._session.close)
        return g

    def raw(self, status="APPROVED", merchant="MERCHANT90", value="5.00"):
        unit=dict(reference_id=self.terms["custom_id"], custom_id=self.terms["custom_id"], payee=dict(merchant_id=merchant), amount=dict(currency_code="USD", value=value))
        if status == "COMPLETED":
            unit["payments"]=dict(captures=[dict(id="CAP90",status="COMPLETED",final_capture=True,amount=dict(currency_code="USD",value=value))])
        return dict(id="ORDER90",intent="CAPTURE",status=status,purchase_units=[unit],links=[dict(rel="payer-action",method="GET",href="https://www.paypal.com/checkoutnow?token=ORDER90")])

    def test_create_exact_terms(self):
        g=self.gateway(); g._api=Mock(side_effect=[self.raw("PAYER_ACTION_REQUIRED"),self.raw("CREATED")])
        result=g.create(request_id=self.terms["custom_id"],**self.terms)
        self.assertEqual(result["status"],"CREATED")
        self.assertEqual(g.approval_url,"https://www.paypal.com/checkoutnow?token=ORDER90")
        body=g._api.call_args_list[0].kwargs["body"]
        self.assertEqual(body["purchase_units"][0]["amount"],dict(currency_code="USD",value="5.00"))
        with self.assertRaises(FineGatewayError): g.create(request_id=self.terms["custom_id"],**self.terms)
        self.assertEqual(g._api.call_count,2)

    def test_capture_verifies_before_and_after(self):
        g=self.gateway(); g._api=Mock(side_effect=[self.raw(),{},self.raw("COMPLETED")])
        result=g.capture(request_id=g.capture_request,provider_reference="ORDER90",**self.terms)
        self.assertEqual(result["captures"][0]["capture_reference"],"CAP90")
        self.assertEqual([c.args[0] for c in g._api.call_args_list],["GET","POST","GET"])
        with self.assertRaises(FineGatewayError): g.capture(request_id=g.capture_request,provider_reference="ORDER90",**self.terms)

    def test_not_approved_no_post(self):
        g=self.gateway(); g._api=Mock(return_value=self.raw("CREATED"))
        with self.assertRaises(FineGatewayError): g.capture(request_id=g.capture_request,provider_reference="ORDER90",**self.terms)
        self.assertEqual(g._api.call_count,1)

    def test_wrong_merchant(self):
        g=self.gateway(); g._api=Mock(return_value=self.raw(merchant="OTHER"))
        with self.assertRaises(FineGatewayError): g.lookup(provider_reference="ORDER90",**self.terms)

    def test_wrong_amount(self):
        g=self.gateway(); g._api=Mock(return_value=self.raw(value="4.99"))
        with self.assertRaises(FineGatewayError): g.lookup(provider_reference="ORDER90",**self.terms)

    def test_malicious_approval(self):
        g=self.gateway(); data=self.raw("CREATED"); data["links"][0]["href"]="https://evil.example/checkoutnow?token=ORDER90"
        g._api=Mock(return_value=data)
        with self.assertRaises(FineGatewayError): g.create(request_id=self.terms["custom_id"],**self.terms)
        self.assertIsNone(g.approval_url)

    def test_wrong_request_id(self):
        g=self.gateway(); g._api=Mock()
        with self.assertRaises(FineGatewayError): g.create(request_id="wrong",**self.terms)
        g._api.assert_not_called()

    def test_disabled(self):
        with self.settings(PAYPAL_LIVE_FINE_ADAPTER_ENABLED=False), self.assertRaises(FineGatewayError): self.gateway()

    def test_redirect_not_followed(self):
        g=self.gateway(); g._session.request=Mock(return_value=NS(status_code=302))
        with self.assertRaises(FineGatewayError): g.lookup(provider_reference="ORDER90",**self.terms)
        self.assertEqual(g._session.request.call_args.args[1],BASE+"/v1/oauth2/token")
        self.assertFalse(g._session.request.call_args.kwargs["allow_redirects"])
