"""End-to-end local LIVE delivery with HTTP mocked and temporary PostgreSQL."""
from unittest.mock import patch
from django.db import transaction
from django.test import TransactionTestCase, override_settings
from . import test_paypal_live_checkout as fixtures
from .models import HistorialCompra, HistorialVenta, Licencia, SubscriptionPaymentContract, Venta, WebpayTransaction
from .payment_orders import cancel_unstarted_order, PaymentOrderError
from .paypal_client import PayPalError
from .paypal_live_delivery import (deliver_live_checkout, confirm_and_deliver_live_checkout,
    recover_and_deliver_live_checkout)
from .license_service import verify_license
from .subscription_membership import active_subscription_ids


@override_settings(PAYPAL_LIVE_ENABLED=True, PAYPAL_LIVE_CONFIG_READY=True,
    PAYPAL_LIVE_CHECKOUT_ADAPTER_ENABLED=True, PAYPAL_COMMERCIAL_FULFILLMENT_ENABLED=True,
    PAYPAL_SUBSCRIPTION_ACTIVATION_ENABLED=True, PAYPAL_SANDBOX_ENABLED=False,
    PAYPAL_LIVE_MERCHANT_ID='MERCHANT90', PAYPAL_LIVE_CLIENT_ID='fake-live-client',
    PAYPAL_LIVE_CLIENT_SECRET='fake-live-secret', PAYPAL_LIVE_CLP_PER_USD='1000',
    PAYPAL_LIVE_RETURN_URL='https://example.com/return', PAYPAL_LIVE_CANCEL_URL='https://example.com/cancel',
    PAYPAL_SANDBOX_CLIENT_ID='fake-test-client', PAYPAL_SANDBOX_CLIENT_SECRET='fake-test-secret',
    LICENSE_SIGNING_KEY='ddpb90-live-delivery-fixture-key-2026', LICENSE_SIGNING_KEY_FALLBACKS=())
class PayPalLiveDeliveryTests(TransactionTestCase):
    cart = fixtures.PayPalLiveCheckoutTests.cart
    subscription = fixtures.PayPalLiveCheckoutTests.subscription
    quote = fixtures.PayPalLiveCheckoutTests.quote
    start = fixtures.PayPalLiveCheckoutTests.start
    confirm = fixtures.PayPalLiveCheckoutTests.confirm
    current = fixtures.PayPalLiveCheckoutTests.current
    raw = fixtures.PayPalLiveCheckoutTests.raw
    http = fixtures.PayPalLiveCheckoutTests.http
    assert_no_delivery = fixtures.PayPalLiveCheckoutTests.assert_no_delivery

    def setUp(self):
        fixtures.PayPalLiveCheckoutTests.setUp(self)

    def pending(self):
        self.start()
        self.state = 'APPROVED'
        return self.current()

    def captured(self):
        a = self.pending()
        self.confirm(a)
        return self.current()

    def deliver(self, a, buyer=None):
        return deliver_live_checkout(buyer_id=(buyer or self.buyer).pk, attempt_id=a.public_id)

    def combined(self, a):
        return confirm_and_deliver_live_checkout(buyer_id=self.buyer.pk, attempt_id=a.public_id)

    def assert_cart_delivered(self, a):
        self.order.refresh_from_db(); a.refresh_from_db()
        self.assertEqual(self.order.status, 'FULFILLED')
        self.assertEqual(self.order.commercial_fulfilled_attempt_id, a.pk)
        self.assertEqual(a.status, 'CAPTURED')
        self.assertEqual(HistorialCompra.objects.filter(payment_attempt=a).count(),1)
        self.assertEqual(HistorialVenta.objects.filter(payment_attempt=a).count(),1)
        self.assertEqual(Licencia.objects.filter(payment_attempt=a).count(),1)
        self.assertTrue(verify_license(Licencia.objects.get(payment_attempt=a)))
        self.assertFalse(Venta.objects.filter(pk=self.sale.pk).exists())
        self.assertFalse(WebpayTransaction.objects.exists())
        self.assertEqual(sum(m=='POST' and u.endswith('/capture') for m,u in self.calls),1)

    def test_cart_confirm_and_deliver_once(self):
        a=self.pending(); first=self.combined(a)
        self.assertTrue(first['fulfilled']); before=list(self.calls)
        self.assertEqual(self.combined(a),first)
        self.assertEqual(self.deliver(a),first); self.assertEqual(self.calls,before)
        self.assert_cart_delivered(a)

    def test_subscription_confirm_and_activate_once(self):
        cancel_unstarted_order(buyer_id=self.buyer.pk, public_id=self.order.public_id)
        self.order=self.subscription(); a=self.pending(); result=self.combined(a)
        self.assertTrue(result['fulfilled']); self.assertTrue(result['commercial_entitlements_granted'])
        self.assertEqual(active_subscription_ids(self.buyer.pk),[self.plan.pk])
        self.assertEqual(SubscriptionPaymentContract.objects.filter(attempt=a).count(),1)
        self.assertEqual(self.deliver(a),result)
        self.assert_no_delivery()
        self.order.refresh_from_db(); self.assertEqual(self.order.status,'FULFILLED')

    def test_pending_cannot_deliver(self):
        a=self.pending(); before=list(self.calls)
        with self.assertRaises(PayPalError): self.deliver(a)
        self.assertEqual(self.calls,before); self.assert_no_delivery()

    def test_foreign_and_disabled_cannot_deliver(self):
        a=self.captured(); before=list(self.calls)
        with self.assertRaises(PayPalError): self.deliver(a,self.other)
        with override_settings(PAYPAL_LIVE_ENABLED=False), self.assertRaises(PayPalError): self.deliver(a)
        with transaction.atomic(), self.assertRaises(PayPalError): self.deliver(a)
        self.assertEqual(self.calls,before); self.assert_no_delivery()

    def test_provider_no_longer_confirms(self):
        a=self.captured(); self.state='APPROVED'
        with self.assertRaises(PayPalError): self.deliver(a)
        self.assert_no_delivery(); self.assertEqual(self.current().status,'CAPTURED')

    def test_provider_capture_reference_mismatch(self):
        a=self.captured(); original=self.raw
        def wrong(attempt):
            data=original(attempt)
            data['purchase_units'][0]['payments']['captures'][0]['id']='OTHER90'
            return data
        with patch.object(self,'raw',side_effect=wrong), self.assertRaises(PayPalError): self.deliver(a)
        self.assert_no_delivery(); self.assertEqual(self.current().capture_reference,'CAP90')

    def test_delivery_failure_preserves_capture_and_retries(self):
        a=self.captured()
        with patch('app.paypal_cart_fulfillment.issue_paypal_license', side_effect=PaymentOrderError('simulated failure')):
            with self.assertRaises(PayPalError): self.deliver(a)
        self.assert_no_delivery(); self.order.refresh_from_db(); self.assertEqual(self.order.status,'REVIEW_REQUIRED')
        self.assertEqual(self.current().status,'CAPTURED')
        self.assertTrue(self.deliver(a)['fulfilled']); self.assert_cart_delivered(a)

    def test_capture_timeout_recovery_delivers_without_second_charge(self):
        a=self.pending(); self.fail_capture=True
        with self.assertRaises(PayPalError): self.combined(a)
        self.assert_no_delivery()
        result=recover_and_deliver_live_checkout(buyer_id=self.buyer.pk,attempt_id=a.public_id)
        self.assertTrue(result['fulfilled']); self.assert_cart_delivered(a)
