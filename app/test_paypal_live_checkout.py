"""Real PostgreSQL transactions with mocked HTTP, never external payments."""
from decimal import Decimal
from unittest.mock import patch, Mock
from uuid import UUID
import requests
from django.db import connection, transaction
from django.test import TransactionTestCase, override_settings
from . import test_payment_order_service as fixtures
from .payment_orders import cancel_unstarted_order
from .models import PaymentOrder, PaymentAttempt, HistorialCompra, HistorialVenta, Licencia, WebpayTransaction
from .paypal_client import PayPalError
from .paypal_live_checkout import (quote_live_checkout, start_live_checkout, confirm_live_checkout,
    recover_live_checkout, _reserve, _claim)


@override_settings(PAYPAL_LIVE_ENABLED=True, PAYPAL_LIVE_CONFIG_READY=True,
    PAYPAL_LIVE_CHECKOUT_ADAPTER_ENABLED=True, PAYPAL_COMMERCIAL_FULFILLMENT_ENABLED=True,
    PAYPAL_SUBSCRIPTION_ACTIVATION_ENABLED=True, PAYPAL_SANDBOX_ENABLED=False,
    PAYPAL_LIVE_MERCHANT_ID='MERCHANT90', PAYPAL_LIVE_CLIENT_ID='fake-live-client',
    PAYPAL_LIVE_CLIENT_SECRET='fake-live-secret', PAYPAL_LIVE_CLP_PER_USD='1000',
    PAYPAL_LIVE_RETURN_URL='https://example.com/return', PAYPAL_LIVE_CANCEL_URL='https://example.com/cancel',
    PAYPAL_SANDBOX_CLIENT_ID='fake-test-client', PAYPAL_SANDBOX_CLIENT_SECRET='fake-test-secret')
class PayPalLiveCheckoutTests(TransactionTestCase):
    cart = fixtures.PaymentOrderServiceTests.cart
    subscription = fixtures.PaymentOrderServiceTests.subscription

    def setUp(self):
        fixtures.PaymentOrderServiceTests.setUp(self)
        self.order = self.cart()
        self.state = 'CREATED'
        self.fail_create = self.fail_capture = self.bad_merchant = False
        self.calls = []
        self.request = self.enterContext(patch('requests.sessions.Session.request', side_effect=self.http))

    def quote(self, buyer=None):
        return quote_live_checkout(buyer_id=(buyer or self.buyer).pk, public_id=self.order.public_id)

    def start(self, token=None):
        return start_live_checkout(buyer_id=self.buyer.pk, public_id=self.order.public_id,
            quote_token=self.quote()['quote_token'] if token is None else token)

    def confirm(self, attempt, buyer=None):
        return confirm_live_checkout(buyer_id=(buyer or self.buyer).pk, attempt_id=attempt.public_id)

    def recover(self, attempt):
        return recover_live_checkout(buyer_id=self.buyer.pk, attempt_id=attempt.public_id)

    def current(self):
        return PaymentAttempt.objects.get(order=self.order)

    def raw(self, a):
        amount = {'currency_code':'USD','value':'1.19'}
        unit = dict(reference_id=str(a.public_id), custom_id=str(a.public_id),
            payee={'merchant_id':'WRONG' if self.bad_merchant else 'MERCHANT90'}, amount=amount)
        if self.state == 'COMPLETED':
            unit['payments'] = {'captures':[dict(id='CAP90', status='COMPLETED', final_capture=True, amount=amount)]}
        return dict(id='ORDER90', intent='CAPTURE', status=self.state, purchase_units=[unit],
            links=[dict(rel='approve', method='GET', href='https://www.paypal.com/checkoutnow?token=ORDER90')])

    def http(self, method, url, **kwargs):
        self.assertFalse(connection.in_atomic_block)
        self.assertTrue(connection.get_autocommit())
        if url.endswith('/v1/oauth2/token'):
            return Mock(status_code=200, json=Mock(return_value={'access_token':'fake-token','token_type':'Bearer'}))
        a = self.current()
        self.calls.append((method,url))
        if method == 'POST' and url.endswith('/v2/checkout/orders'):
            self.assertEqual(a.status,'STARTING')
            self.assertEqual(a.exchange_rate_clp_per_usd,Decimal('1000'))
            self.assertEqual(kwargs['headers']['PayPal-Request-Id'],str(a.public_id))
            if self.fail_create:
                raise requests.Timeout()
        elif method == 'POST' and url.endswith('/capture'):
            self.assertEqual(a.status,'REVIEW_REQUIRED')
            self.assertEqual(a.order.status,'REVIEW_REQUIRED')
            self.assertEqual(kwargs['headers']['PayPal-Request-Id'],'c-'+str(a.public_id))
            self.state = 'COMPLETED'
            if self.fail_capture:
                raise requests.Timeout()
        else:
            self.assertEqual(method,'GET')
            self.assertEqual(a.provider_reference,'ORDER90')
        return Mock(status_code=200, json=Mock(return_value=self.raw(a)))

    def assert_no_delivery(self):
        for model in (HistorialCompra, HistorialVenta, Licencia, WebpayTransaction):
            self.assertFalse(model.objects.exists())
        self.sale.refresh_from_db()
        self.assertFalse(self.sale.completada)

    def test_quote_and_creation_persist_before_http(self):
        q=self.quote(); self.assertEqual(q['amount_minor'],119); self.assertEqual(q['environment'],'LIVE')
        self.assertFalse(PaymentAttempt.objects.exists()); self.request.assert_not_called()
        result=self.start(q['quote_token']); a=self.current()
        self.assertEqual(result['attempt_id'],str(a.public_id)); self.assertEqual(a.status,'PENDING')
        self.assertEqual(a.provider_reference,'ORDER90'); self.assert_no_delivery()
        self.assertEqual([m for m,u in self.calls],['POST','GET'])

    def test_duplicate_creation_blocked(self):
        token=self.quote()['quote_token']; self.start(token)
        with self.assertRaises(PayPalError): self.start(token)
        self.assertEqual(PaymentAttempt.objects.count(),1)
        self.assertEqual([m for m,u in self.calls],['POST','GET'])

    def test_disabled_foreign_and_tampered_quote(self):
        with override_settings(PAYPAL_LIVE_ENABLED=False), self.assertRaises(PayPalError): self.quote()
        with self.assertRaises(PayPalError): self.quote(self.other)
        with self.assertRaises(PayPalError): self.start(self.quote()['quote_token']+'x')
        self.request.assert_not_called(); self.assertFalse(PaymentAttempt.objects.exists())

    def test_rate_changed_requires_new_quote(self):
        token=self.quote()['quote_token']
        with override_settings(PAYPAL_LIVE_CLP_PER_USD='1100'), self.assertRaises(PayPalError): self.start(token)
        self.request.assert_not_called(); self.assertFalse(PaymentAttempt.objects.exists())

    def test_uncertain_creation_no_retry(self):
        token=self.quote()['quote_token']; self.fail_create=True
        with self.assertRaises(PayPalError): self.start(token)
        a=self.current(); self.assertEqual(a.status,'REVIEW_REQUIRED'); self.assertIsNone(a.provider_reference)
        with self.assertRaises(PayPalError): self.start(token)
        with self.assertRaises(PayPalError): self.recover(a)
        self.assertEqual([m for m,u in self.calls],['POST']); self.assert_no_delivery()

    def test_mismatch_retains_reference(self):
        self.bad_merchant=True
        with self.assertRaises(PayPalError): self.start()
        a=self.current(); self.assertEqual(a.status,'REVIEW_REQUIRED'); self.assertEqual(a.provider_reference,'ORDER90')
        with self.assertRaises(PayPalError): self.confirm(a)
        self.assert_no_delivery()

    def test_unapproved_no_claim(self):
        self.start(); a=self.current()
        with self.assertRaises(PayPalError): self.confirm(a)
        self.assertEqual(self.current().status,'PENDING'); self.assertEqual([m for m,u in self.calls],['POST','GET','GET'])
        self.state='APPROVED'; self.assertEqual(self.confirm(a)['status'],'CAPTURED')

    def test_capture_once_and_no_entitlements(self):
        self.start(); a=self.current(); self.state='APPROVED'
        result=self.confirm(a); self.assertEqual(self.confirm(a),result); self.assertEqual(self.recover(a),result)
        self.assertEqual(self.current().capture_reference,'CAP90'); self.assertFalse(result['fulfilled'])
        self.assertEqual(sum(u.endswith('/capture') for m,u in self.calls if m=='POST'),1)
        self.assert_no_delivery()

    def test_timeout_capture_read_only_recovery(self):
        self.start(); a=self.current(); self.state='APPROVED'; self.fail_capture=True
        with self.assertRaises(PayPalError): self.confirm(a)
        self.assertEqual(self.current().status,'REVIEW_REQUIRED')
        with self.assertRaises(PayPalError): self.confirm(a)
        self.assertEqual(self.recover(a)['status'],'CAPTURED')
        self.assertEqual(sum(u.endswith('/capture') for m,u in self.calls if m=='POST'),1)
        self.assert_no_delivery()

    def test_crash_after_claim_blocks_capture(self):
        self.start(); a=self.current(); _claim(self.buyer.pk,a.public_id)
        self.state='APPROVED'
        with self.assertRaises(PayPalError): self.confirm(a)
        with self.assertRaises(PayPalError): self.recover(a)
        self.assertEqual(sum(u.endswith('/capture') for m,u in self.calls if m=='POST'),0)
        self.assertEqual(self.current().status,'REVIEW_REQUIRED')

    def test_foreign_confirmation_and_atomic_block(self):
        token=self.quote()['quote_token']
        with transaction.atomic(), self.assertRaises(PayPalError): self.start(token)
        self.request.assert_not_called(); self.start(token); a=self.current()
        before=list(self.calls)
        with self.assertRaises(PayPalError): self.confirm(a,self.other)
        with transaction.atomic(), self.assertRaises(PayPalError): self.confirm(a)
        self.assertEqual(before,self.calls)

    def test_subscription_flag_and_flow(self):
        cancel_unstarted_order(buyer_id=self.buyer.pk, public_id=self.order.public_id)
        self.order=self.subscription()
        with override_settings(PAYPAL_SUBSCRIPTION_ACTIVATION_ENABLED=False), self.assertRaises(PayPalError): self.quote()
        self.request.assert_not_called(); self.start(); a=self.current(); self.state='APPROVED'
        self.assertFalse(self.confirm(a)['fulfilled']); self.assert_no_delivery()
