from types import SimpleNamespace as NS
from uuid import uuid4
from unittest.mock import patch, Mock
from django.test import SimpleTestCase, override_settings
from .paypal_subscription_refund_gateway import (
    PayPalSubscriptionRefundGateway, RefundGatewayError, merchant_fingerprint, BASE,
)


@override_settings(PAYPAL_LIVE_REFUND_ADAPTER_ENABLED=True,
    PAYPAL_SUBSCRIPTION_REFUND_PROCESSING_ENABLED=True, PAYPAL_SANDBOX_ENABLED=False)
class PayPalSubscriptionRefundGatewayTests(SimpleTestCase):
    def setUp(self):
        self.fingerprint = merchant_fingerprint("MERCHANT90")
        self.capture = NS(pk=1, provider="PAYPAL", environment="LIVE", status="CAPTURED", currency="USD",
                          merchant_fingerprint=self.fingerprint, amount_minor=123, capture_reference="CAPTURE90",
                          provider_reference="ORDER90", public_id=uuid4(),
                          order=NS(kind="SUBSCRIPTION", status="FULFILLED", commercial_fulfilled_attempt_id=1))
        self.reservation = NS(capture=self.capture, request_id=uuid4(), amount_minor=123)
        p = patch("app.paypal_subscription_refund_gateway.connection", NS(in_atomic_block=False, get_autocommit=lambda: True))
        p.start()
        self.addCleanup(p.stop)
        self.amount = dict(currency_code="USD", value="1.23")
        self.unit = dict(payee={"merchant_id":"MERCHANT90"}, reference_id=str(self.capture.public_id),
                         custom_id=str(self.capture.public_id), amount=self.amount,
                         payments={"captures":[dict(id="CAPTURE90", final_capture=True, amount=self.amount, status="COMPLETED")]})
        self.order = dict(id="ORDER90", intent="CAPTURE", status="COMPLETED", purchase_units=[self.unit])
        self.detail = dict(id="CAPTURE90", amount=self.amount, status="COMPLETED")
        self.refund = dict(id="REFUND90", amount=self.amount, status="COMPLETED", links=[
            dict(rel="up", method="GET", href=BASE+"/v2/payments/captures/CAPTURE90")])

    def gateway(self):
        g = PayPalSubscriptionRefundGateway(reservation=self.reservation, client_id="mock-id", client_secret="mock-secret", merchant_id="MERCHANT90")
        self.addCleanup(g._session.close)
        return g

    def submit(self, g):
        return g.submit(request_id=str(self.reservation.request_id), capture_reference="CAPTURE90", amount_minor=123, merchant_fingerprint=self.fingerprint)

    def response(self, data, status=200):
        return Mock(status_code=status, json=Mock(return_value=data))

    def wire(self, g, *rows):
        oauth = dict(access_token="mock-token", token_type="Bearer")
        mocked = Mock(side_effect=[r for row in rows for r in (self.response(oauth), self.response(row))])
        # Replace only this instance; the runner still blocks every external HTTP request.
        g._session.request = mocked
        return mocked

    @override_settings(PAYPAL_LIVE_REFUND_ADAPTER_ENABLED=False)
    def test_disabled(self):
        with self.assertRaises(RefundGatewayError): self.gateway()

    def test_sandbox_capture_rejected(self):
        self.capture.environment="TEST"
        with self.assertRaises(RefundGatewayError): self.gateway()

    def test_merchant_mismatch_rejected(self):
        self.capture.merchant_fingerprint="a"*64
        with self.assertRaises(RefundGatewayError): self.gateway()

    def test_submit_exact_amount_and_request_id(self):
        g=self.gateway(); wire=self.wire(g,self.order,self.detail,self.refund)
        result=self.submit(g)
        self.assertEqual(result["refund_reference"],"REFUND90")
        call=wire.call_args
        self.assertEqual(call.args,("POST",BASE+"/v2/payments/captures/CAPTURE90/refund"))
        self.assertEqual(call.kwargs["json"],{"amount":self.amount})
        self.assertEqual(call.kwargs["headers"]["PayPal-Request-Id"],str(self.reservation.request_id))
        self.assertFalse(call.kwargs["allow_redirects"]); self.assertTrue(call.kwargs["verify"])
        self.assertFalse(g._session.trust_env)
        with self.assertRaises(RefundGatewayError): self.submit(g)
        self.assertEqual(wire.call_count,6)

    def test_wrong_order_merchant_no_refund(self):
        self.unit["payee"]["merchant_id"]="OTHER"
        g=self.gateway(); wire=self.wire(g,self.order)
        with self.assertRaises(RefundGatewayError): self.submit(g)
        self.assertEqual(wire.call_count,2)

    def test_prior_partial_refund_no_submit(self):
        self.unit["payments"]["captures"][0]["status"]="PARTIALLY_REFUNDED"
        g=self.gateway(); wire=self.wire(g,self.order)
        with self.assertRaises(RefundGatewayError): self.submit(g)
        self.assertEqual(wire.call_count,2)

    def test_malicious_capture_link_rejected(self):
        self.refund["links"][0]["href"]="https://example.com/v2/payments/captures/CAPTURE90"
        g=self.gateway(); self.wire(g,self.order,self.detail,self.refund)
        with self.assertRaises(RefundGatewayError): self.submit(g)

    def test_lookup_requires_full_refund(self):
        g=self.gateway(); self.wire(g,self.refund,self.order,self.detail)
        with self.assertRaises(RefundGatewayError): g.lookup("REFUND90")

    def test_lookup_verified_completed(self):
        self.unit["payments"]["captures"][0]["status"]="REFUNDED"; self.detail["status"]="REFUNDED"
        g=self.gateway(); wire=self.wire(g,self.refund,self.order,self.detail)
        self.assertEqual(g.lookup("REFUND90")["status"],"COMPLETED")
        self.assertTrue(all(c.args[0]=="GET" for c in wire.call_args_list[1::2]))

    def test_lookup_wrong_amount(self):
        self.refund["amount"]={"currency_code":"USD","value":"0.01"}
        g=self.gateway(); wire=self.wire(g,self.refund)
        with self.assertRaises(RefundGatewayError): g.lookup("REFUND90")
        self.assertEqual(wire.call_count,2)

    def test_pending_lookup_is_not_confirmation(self):
        self.refund["status"]="PENDING"
        g=self.gateway(); self.wire(g,self.refund,self.order,self.detail)
        self.assertEqual(g.lookup("REFUND90")["status"],"PENDING")

    def test_redirect_response_rejected(self):
        g=self.gateway(); g._session.request=Mock(return_value=self.response({},302))
        with self.assertRaises(RefundGatewayError): self.submit(g)
        self.assertEqual(g._session.request.call_count,1)
