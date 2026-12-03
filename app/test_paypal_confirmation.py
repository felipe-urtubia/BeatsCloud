from copy import deepcopy
from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth.models import User
from django.db import connection, IntegrityError, transaction
from django.test import TransactionTestCase, override_settings

from .models import PaymentAttempt, PaymentOrder, Usuario, HistorialCompra, Licencia, WebpayTransaction
from .paypal_client import PayPalSandboxClient, PayPalError
from .paypal_confirmation import confirm_paypal, recover_paypal, cancel_pending_paypal


@override_settings(PAYPAL_SANDBOX_ENABLED=True, PAYPAL_SANDBOX_CLIENT_ID='fixture-id',
                   PAYPAL_SANDBOX_CLIENT_SECRET='fixture-secret', PAYPAL_SANDBOX_MERCHANT_ID='MERCHANT123')
class PayPalConfirmationTests(TransactionTestCase):
    def setUp(self):
        self.buyer = User.objects.create_user(username='capture-buyer')
        self.other = User.objects.create_user(username='capture-other')
        for user in (self.buyer, self.other):
            Usuario.objects.create(user=user, tipo_usu=Usuario.ARTISTA)
        self.order = PaymentOrder.objects.create(buyer=self.buyer, kind='CART', amount_clp=1190,
            cart_snapshot=[dict(venta_id=1, track_id=1, precio=1000, iva=190)])
        with PayPalSandboxClient(client_id='fixture-id', client_secret='fixture-secret', merchant_id='MERCHANT123') as client:
            self.a = PaymentAttempt.objects.create(order=self.order, provider='PAYPAL', environment='TEST',
                merchant_fingerprint=client.merchant_fingerprint, currency='USD', amount_minor=119,
                provider_reference='ORDER123', status='PENDING')
        self.get = self.enterContext(patch.object(PayPalSandboxClient, 'get_order'))
        self.capture = self.enterContext(patch.object(PayPalSandboxClient, 'capture_order', side_effect=self.capture_call))
        self.get.side_effect = [self.details('APPROVED'), self.details('COMPLETED')]

    def tearDown(self):
        self.assertFalse(HistorialCompra.objects.exists())
        self.assertFalse(Licencia.objects.exists())
        self.assertFalse(WebpayTransaction.objects.exists())

    def details(self, status):
        unit = dict(reference_id=str(self.a.public_id), custom_id=str(self.a.public_id),
                    payee=dict(merchant_id='MERCHANT123'), amount=dict(currency_code='USD', value='1.19'))
        if status == 'COMPLETED':
            unit['payments'] = dict(captures=[dict(id='CAPTURE123', status='COMPLETED', final_capture=True,
                amount=dict(currency_code='USD', value='1.19'))])
        return dict(id='ORDER123', intent='CAPTURE', status=status, purchase_units=[unit])

    def capture_call(self, **kw):
        self.assertFalse(connection.in_atomic_block)
        self.a.refresh_from_db()
        self.order.refresh_from_db()
        self.assertEqual((self.a.status, self.order.status), ('REVIEW_REQUIRED', 'REVIEW_REQUIRED'))
        self.assertEqual(kw, dict(order_id='ORDER123', request_id='c-' + str(self.a.public_id)))
        return self.details('COMPLETED')

    def confirm(self, buyer=None):
        return confirm_paypal(buyer_id=(buyer or self.buyer).pk, attempt_id=self.a.public_id)

    def recover(self):
        return recover_paypal(buyer_id=self.buyer.pk, attempt_id=self.a.public_id)

    def review(self):
        self.a.refresh_from_db()
        self.order.refresh_from_db()
        self.assertEqual((self.a.status, self.order.status), ('REVIEW_REQUIRED', 'REVIEW_REQUIRED'))
        self.assertIsNone(self.a.capture_reference)

    def test_capture_success(self):
        result = self.confirm()
        self.a.refresh_from_db()
        self.order.refresh_from_db()
        self.assertEqual(self.a.status, 'CAPTURED')
        self.assertEqual(self.a.capture_reference, 'CAPTURE123')
        self.assertIsNotNone(self.a.capture_verified_at)
        self.assertEqual(self.order.status, 'REVIEW_REQUIRED')
        self.assertFalse(result['fulfilled'])
        self.capture.assert_called_once()
        self.assertEqual(self.get.call_count, 2)

    def test_idempotent_confirmation(self):
        self.assertEqual(self.confirm(), self.confirm())
        self.capture.assert_called_once()
        self.assertEqual(self.get.call_count, 2)

    def test_other_buyer(self):
        with self.assertRaises(PayPalError): self.confirm(self.other)
        self.get.assert_not_called()
        self.capture.assert_not_called()

    def test_disabled(self):
        with self.settings(PAYPAL_SANDBOX_ENABLED=False), self.assertRaises(PayPalError): self.confirm()
        self.get.assert_not_called()
        self.capture.assert_not_called()

    def test_changed_merchant(self):
        with self.settings(PAYPAL_SANDBOX_MERCHANT_ID='OTHER'), self.assertRaises(PayPalError): self.confirm()
        self.get.assert_not_called()
        self.capture.assert_not_called()

    def test_not_approved(self):
        self.get.side_effect = [self.details('CREATED')]
        with self.assertRaises(PayPalError): self.confirm()
        self.a.refresh_from_db()
        self.order.refresh_from_db()
        self.assertEqual((self.a.status, self.order.status), ('PENDING', 'OPEN'))
        self.capture.assert_not_called()

    def test_wrong_order_amount(self):
        data = self.details('APPROVED')
        data['purchase_units'][0]['amount']['value'] = '0.01'
        self.get.side_effect = [data]
        with self.assertRaises(PayPalError): self.confirm()
        self.review()
        self.capture.assert_not_called()

    def test_pending_capture(self):
        data = self.details('COMPLETED')
        data['purchase_units'][0]['payments']['captures'][0]['status'] = 'PENDING'
        self.get.side_effect = [self.details('APPROVED'), data]
        with self.assertRaises(PayPalError): self.confirm()
        self.review()
        self.capture.assert_called_once()

    def test_capture_amount_wrong(self):
        data = self.details('COMPLETED')
        data['purchase_units'][0]['payments']['captures'][0]['amount']['value'] = '0.01'
        self.get.side_effect = [self.details('APPROVED'), data]
        with self.assertRaises(PayPalError): self.confirm()
        self.review()

    def test_capture_uncertain_then_recover(self):
        self.capture.side_effect = PayPalError('timeout')
        with self.assertRaises(PayPalError): self.confirm()
        self.review()
        with self.assertRaises(PayPalError): self.confirm()
        self.assertEqual(self.recover()['status'], 'CAPTURED')
        self.capture.assert_called_once()

    def test_already_captured_at_provider(self):
        self.get.side_effect = [self.details('COMPLETED')]
        self.assertEqual(self.confirm()['status'], 'CAPTURED')
        self.capture.assert_not_called()

    def test_recovery_never_captures_approved_order(self):
        self.capture.side_effect = PayPalError('timeout')
        self.get.side_effect = [self.details('APPROVED'), self.details('APPROVED')]
        with self.assertRaises(PayPalError): self.confirm()
        with self.assertRaises(PayPalError): self.recover()
        self.review()
        self.capture.assert_called_once()

    def test_nonfinal_capture(self):
        data = self.details('COMPLETED')
        data['purchase_units'][0]['payments']['captures'][0]['final_capture'] = False
        self.get.side_effect = [self.details('APPROVED'), data]
        with self.assertRaises(PayPalError): self.confirm()
        self.review()

    def test_db_requires_evidence(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            PaymentAttempt.objects.filter(pk=self.a.pk).update(status='CAPTURED')
        self.capture.assert_not_called()

    def test_cancel_pending_verified_and_idempotent(self):
        self.get.side_effect = [self.details('CREATED')]
        for _ in range(2):
            order = cancel_pending_paypal(buyer_id=self.buyer.pk, public_id=self.order.public_id, attempt_id=self.a.public_id)
            self.assertEqual(order.status, 'CANCELLED')
        self.a.refresh_from_db()
        self.assertEqual(self.a.status, 'CANCELLED')
        self.assertEqual(self.get.call_count, 1)
        self.capture.assert_not_called()
        with self.assertRaises(PayPalError):
            self.confirm()
        self.capture.assert_not_called()
        from .payment_checkout_conflicts import require_no_open_payment_order
        with transaction.atomic():
            require_no_open_payment_order(self.buyer.pk)

    def test_cancel_refuses_approved_and_completed(self):
        for status in ('APPROVED', 'COMPLETED'):
            self.get.side_effect = [self.details(status)]
            with self.assertRaises(PayPalError):
                cancel_pending_paypal(buyer_id=self.buyer.pk, public_id=self.order.public_id, attempt_id=self.a.public_id)
            self.order.refresh_from_db()
            self.a.refresh_from_db()
            self.assertEqual((self.order.status, self.a.status), ('OPEN', 'PENDING'))
        self.capture.assert_not_called()

    def test_cancel_refuses_wrong_owner_and_order(self):
        for buyer, order_id in ((self.other.pk, self.order.public_id), (self.buyer.pk, uuid4())):
            with self.assertRaises(PayPalError):
                cancel_pending_paypal(buyer_id=buyer, public_id=order_id, attempt_id=self.a.public_id)
        self.get.assert_not_called()
        self.capture.assert_not_called()

    def test_cancel_provider_error_keeps_reservation(self):
        self.get.side_effect = PayPalError('timeout')
        with self.assertRaises(PayPalError):
            cancel_pending_paypal(buyer_id=self.buyer.pk, public_id=self.order.public_id, attempt_id=self.a.public_id)
        self.order.refresh_from_db()
        self.a.refresh_from_db()
        self.assertEqual((self.order.status, self.a.status), ('OPEN', 'PENDING'))
        self.capture.assert_not_called()

    def test_cancel_concurrent_claim_stays_blocked(self):
        def race(_reference):
            PaymentOrder.objects.filter(pk=self.order.pk).update(status='REVIEW_REQUIRED')
            PaymentAttempt.objects.filter(pk=self.a.pk).update(status='REVIEW_REQUIRED')
            return self.details('CREATED')
        self.get.side_effect = race
        with self.assertRaises(PayPalError):
            cancel_pending_paypal(buyer_id=self.buyer.pk, public_id=self.order.public_id, attempt_id=self.a.public_id)
        self.review()
        self.capture.assert_not_called()
