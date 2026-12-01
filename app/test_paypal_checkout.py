from unittest.mock import patch
from django.contrib.auth.models import User
from django.test import TransactionTestCase, override_settings
from .models import PaymentOrder, PaymentAttempt, Usuario, HistorialCompra, WebpayTransaction
from .paypal_checkout import quote_paypal, start_paypal
from .paypal_client import PayPalError, PayPalSandboxClient


@override_settings(PAYPAL_SANDBOX_ENABLED=True, PAYPAL_SANDBOX_CLP_PER_USD='1000',
    PAYPAL_SANDBOX_CLIENT_ID='fixture-id', PAYPAL_SANDBOX_CLIENT_SECRET='fixture-secret',
    PAYPAL_SANDBOX_MERCHANT_ID='MERCHANT123',
    PAYPAL_SANDBOX_RETURN_URL='https://example.test/return',
    PAYPAL_SANDBOX_CANCEL_URL='https://example.test/cancel')
class PayPalCheckoutTests(TransactionTestCase):
    def setUp(self):
        self.buyer = User.objects.create_user(username='paypal-checkout-buyer')
        Usuario.objects.create(user=self.buyer, tipo_usu=Usuario.ARTISTA)
        self.other = User.objects.create_user(username='paypal-checkout-other')
        Usuario.objects.create(user=self.other, tipo_usu=Usuario.ARTISTA)
        self.order = PaymentOrder.objects.create(buyer=self.buyer, kind='CART', amount_clp=1190,
            cart_snapshot=[dict(venta_id=1, track_id=1, precio=1000, iva=190)])
        self.create = self.enterContext(patch.object(PayPalSandboxClient, 'create_order', side_effect=self.created))
        self.get = self.enterContext(patch.object(PayPalSandboxClient, 'get_order', side_effect=self.details))
        self.capture = self.enterContext(patch.object(PayPalSandboxClient, 'capture_order'))

    def tearDown(self):
        self.capture.assert_not_called()
        self.assertFalse(HistorialCompra.objects.exists())

    def created(self, **kw):
        from django.db import connection
        self.assertFalse(connection.in_atomic_block)
        a = PaymentAttempt.objects.get(public_id=kw['reference'])
        self.assertEqual(a.status, 'STARTING')
        self.assertEqual(kw['request_id'], str(a.public_id))
        return dict(id='PAYPAL123', status='PAYER_ACTION_REQUIRED', links=[
            dict(rel='payer-action', method='GET', href='https://www.sandbox.paypal.com/checkoutnow?token=PAYPAL123')])

    def details(self, order_id):
        a = PaymentAttempt.objects.get(order=self.order)
        self.assertEqual(a.provider_reference, order_id)
        return dict(id=order_id, intent='CAPTURE', status='PAYER_ACTION_REQUIRED', purchase_units=[dict(
            reference_id=str(a.public_id), custom_id=str(a.public_id), payee=dict(merchant_id='MERCHANT123'),
            amount=dict(currency_code='USD', value='1.19'))])

    def quote(self, buyer=None):
        return quote_paypal(buyer_id=(buyer or self.buyer).pk, public_id=self.order.public_id)

    def start(self, token=None):
        return start_paypal(buyer_id=self.buyer.pk, public_id=self.order.public_id,
                            quote_token=self.quote()['quote_token'] if token is None else token)

    def assert_review(self):
        self.order.refresh_from_db()
        a = PaymentAttempt.objects.get(order=self.order)
        self.assertEqual(a.status, 'REVIEW_REQUIRED')
        self.assertEqual(self.order.status, 'REVIEW_REQUIRED')
        return a

    def test_quote(self):
        q = self.quote()
        self.assertEqual((q['amount_clp'], q['amount_minor'], q['currency']), (1190, 119, 'USD'))
        self.assertFalse(PaymentAttempt.objects.exists())
        self.create.assert_not_called()

    def test_other_buyer(self):
        with self.assertRaises(PayPalError):
            self.quote(self.other)
        self.create.assert_not_called()

    def test_disabled(self):
        with self.settings(PAYPAL_SANDBOX_ENABLED=False), self.assertRaises(PayPalError):
            self.quote()
        self.create.assert_not_called()

    def test_bad_rate(self):
        for rate in (None, '0', 'NaN', 'Infinity', '1000000', 1000):
            with self.subTest(rate=rate), self.settings(PAYPAL_SANDBOX_CLP_PER_USD=rate), self.assertRaises(PayPalError):
                self.quote()
        self.create.assert_not_called()

    def test_changed_rate(self):
        token = self.quote()['quote_token']
        with self.settings(PAYPAL_SANDBOX_CLP_PER_USD='900'), self.assertRaises(PayPalError):
            self.start(token)
        self.assertFalse(PaymentAttempt.objects.exists())
        self.create.assert_not_called()

    def test_bad_token(self):
        with self.assertRaises(PayPalError):
            self.start('bad-token')
        self.assertFalse(PaymentAttempt.objects.exists())
        self.create.assert_not_called()

    def test_pending(self):
        result = self.start()
        a = PaymentAttempt.objects.get(order=self.order)
        self.assertEqual((a.status, a.provider_reference, a.amount_minor), ('PENDING', 'PAYPAL123', 119))
        self.assertEqual(result['attempt_id'], str(a.public_id))
        self.create.assert_called_once()
        self.get.assert_called_once()

    def test_duplicate(self):
        token = self.quote()['quote_token']
        self.start(token)
        with self.assertRaises(PayPalError):
            self.start(token)
        self.create.assert_called_once()

    def test_create_uncertain(self):
        self.create.side_effect = PayPalError('timeout')
        with self.assertRaises(PayPalError):
            self.start()
        self.assertIsNone(self.assert_review().provider_reference)
        self.get.assert_not_called()

    def test_get_uncertain(self):
        self.get.side_effect = PayPalError('timeout')
        with self.assertRaises(PayPalError):
            self.start()
        self.assertEqual(self.assert_review().provider_reference, 'PAYPAL123')

    def test_wrong_redirect(self):
        self.create.side_effect = None
        self.create.return_value = dict(id='PAYPAL123', status='CREATED', links=[dict(rel='approve', method='GET', href='https://evil.test/checkoutnow?token=PAYPAL123')])
        with self.assertRaises(PayPalError):
            self.start()
        self.assert_review()
        self.get.assert_not_called()

    def test_amount_mismatch(self):
        def details(order_id):
            data = self.details(order_id)
            data['purchase_units'][0]['amount']['value'] = '0.01'
            return data
        self.get.side_effect = details
        with self.assertRaises(PayPalError):
            self.start()
        self.assert_review()

    def test_wrong_merchant(self):
        def details(order_id):
            data = self.details(order_id)
            data['purchase_units'][0]['payee']['merchant_id'] = 'OTHER'
            return data
        self.get.side_effect = details
        with self.assertRaises(PayPalError):
            self.start()
        self.assert_review()

    def test_webpay_conflict(self):
        token = self.quote()['quote_token']
        WebpayTransaction.objects.create(user=self.buyer, buy_order='paypal-conflict', session_id='fixture', amount=1190)
        with self.assertRaises(PayPalError):
            self.start(token)
        self.create.assert_not_called()
