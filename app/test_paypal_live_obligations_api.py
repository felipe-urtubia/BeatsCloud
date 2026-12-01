import json
from unittest.mock import MagicMock, patch
from django.test import Client, TransactionTestCase, override_settings
from django.urls import reverse
from . import test_paypal_subscription_fine_order as fixtures
from . import test_paypal_subscription_fine_persistence as persistence_fixtures
from .models import PayPalSubscriptionFineOrder, PayPalSubscriptionFineCapture, PayPalSubscriptionRefundExecution


@override_settings(PAYPAL_LIVE_ENABLED=True, PAYPAL_LIVE_CONFIG_READY=True, PAYPAL_SANDBOX_ENABLED=False,
    PAYPAL_COMMERCIAL_FULFILLMENT_ENABLED=True, PAYPAL_SUBSCRIPTION_ACTIVATION_ENABLED=True,
    PAYPAL_SUBSCRIPTION_FINE_RESERVATION_ENABLED=True, PAYPAL_SUBSCRIPTION_FINE_QUOTE_ENABLED=True,
    PAYPAL_SUBSCRIPTION_FINE_CLP_PER_USD='1000', PAYPAL_SUBSCRIPTION_FINE_ORDER_ENABLED=True,
    PAYPAL_SUBSCRIPTION_FINE_CAPTURE_ENABLED=True, PAYPAL_LIVE_FINE_ADAPTER_ENABLED=True,
    PAYPAL_SUBSCRIPTION_REFUND_RESERVATION_ENABLED=True, PAYPAL_SUBSCRIPTION_REFUND_PROCESSING_ENABLED=True,
    PAYPAL_LIVE_REFUND_ADAPTER_ENABLED=True, PAYPAL_LIVE_CLIENT_ID='fake-live',
    PAYPAL_LIVE_CLIENT_SECRET='fake-secret', PAYPAL_LIVE_MERCHANT_ID='MERCHANT90',
    PAYPAL_LIVE_RETURN_URL='https://example.com/return', PAYPAL_LIVE_CANCEL_URL='https://example.com/cancel')
class PayPalLiveObligationsAPITests(TransactionTestCase):
    subscription = fixtures.PayPalSubscriptionFineOrderTests.subscription
    capture = fixtures.PayPalSubscriptionFineOrderTests.capture
    activate = fixtures.PayPalSubscriptionFineOrderTests.activate
    post_report = fixtures.PayPalSubscriptionFineOrderTests.post_report
    create_report = fixtures.PayPalSubscriptionFineOrderTests.create_report
    raw_report = fixtures.PayPalSubscriptionFineOrderTests.raw_report
    policy_order = fixtures.PayPalSubscriptionFineOrderTests.policy_order
    resolved = fixtures.PayPalSubscriptionFineOrderTests.resolved
    valid = fixtures.PayPalSubscriptionFineOrderTests.valid
    register = fixtures.PayPalSubscriptionFineOrderTests.register
    reserve = fixtures.PayPalSubscriptionFineOrderTests.reserve
    quote = fixtures.PayPalSubscriptionFineOrderTests.quote
    verify = fixtures.PayPalSubscriptionFineOrderTests.verify
    persist = fixtures.PayPalSubscriptionFineOrderTests.persist
    evidence = fixtures.PayPalSubscriptionFineOrderTests.evidence

    def setUp(self):
        persistence_fixtures.PayPalSubscriptionFinePersistenceTests.setUp(self)
        self.obligation_id = self.reservation.obligation_id
        self.client.force_login(self.producer.user)
        self.completed = False
        self.fine = MagicMock()
        self.fine.__enter__.return_value = self.fine
        self.fine.create.side_effect = self.evidence
        self.fine.approval_url = 'https://www.paypal.com/checkoutnow?token=FINEORDER90'
        self.fine.lookup.side_effect = self.lookup
        self.fine.capture.side_effect = self.capture_result
        p = patch('app.paypal_live_obligations_api._fine_gateway', return_value=self.fine)
        self.fine_factory = p.start(); self.addCleanup(p.stop)
        self.refund = MagicMock()
        self.refund.__enter__.return_value = self.refund
        p = patch('app.paypal_live_obligations_api._refund_gateway', return_value=self.refund)
        self.refund_factory = p.start(); self.addCleanup(p.stop)

    def lookup(self, **terms):
        captures = [dict(capture_reference='FINECAPTURE90', status='COMPLETED', final_capture=True,
            amount_minor=500, currency='USD', refunds=[])] if self.completed else []
        return dict(terms, status='COMPLETED' if self.completed else 'APPROVED', captures=captures)

    def capture_result(self, request_id, **terms):
        self.assertEqual(PayPalSubscriptionFineCapture.objects.get().status, 'PROCESSING')
        self.completed = True
        return self.lookup(**terms)

    def url(self, name, **kwargs):
        return reverse('api_ddpb90_live_economic_'+name, kwargs=kwargs)

    def post(self, name, data=None, **kwargs):
        return self.client.post(self.url(name, **kwargs), data=json.dumps({} if data is None else data),
            content_type='application/json')

    def fine_quote(self):
        r = self.post('fine_quote', {'expected_amount_clp':5000}, obligation_id=self.obligation_id)
        self.assertEqual(r.status_code, 200, r.content)
        return r.json()

    def start(self):
        q = self.fine_quote()
        r = self.post('fine_accept', {'quote_token':q['quote_token']}, reservation_id=q['reservation_id'])
        self.assertEqual(r.status_code, 201, r.content)
        intent_id = r.json()['intent_id']
        r = self.post('fine_start', intent_id=intent_id)
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()['status'], 'PENDING')
        return intent_id, r.json()['order_id']

    def reserve_refund(self):
        self.client.force_login(self.staff)
        r = self.post('refund_reserve', obligation_id=self.obligation_id)
        self.assertEqual(r.status_code, 201, r.content)
        rid = r.json()['reservation_id']
        from .models import PayPalSubscriptionRefundAttempt
        row = PayPalSubscriptionRefundAttempt.objects.get(pk=rid)
        evidence = dict(environment='LIVE', merchant_fingerprint=row.capture.merchant_fingerprint,
            capture_reference=row.capture.capture_reference, currency='USD', amount_minor=row.amount_minor,
            refund_reference='REFUND90', status='COMPLETED')
        self.refund.submit.return_value = dict(evidence)
        self.refund.lookup.return_value = dict(evidence)
        return rid

    def test_state_private_read_with_disabled_flags(self):
        url = self.url('fine_state', obligation_id=self.obligation_id)
        owner = str(self.producer.user_id)
        with override_settings(PAYPAL_LIVE_ENABLED=False):
            r = self.client.get(url, HTTP_X_REPORT_OWNER=owner)
            self.assertEqual(r.status_code, 200, r.content)
            self.assertFalse(r.json()['enabled'])
            self.assertEqual(r.json()['reservation_id'], self.reservation.pk)
            self.assertIsNone(r.json()['intent'])
            self.assertIsNone(r.json()['order'])
        self.assertEqual(self.client.get(url, HTTP_X_REPORT_OWNER=str(self.buyer.pk)).status_code,409)
        self.assertEqual(self.client.get(url+'?bad=1', HTTP_X_REPORT_OWNER=owner).status_code,400)
        self.assertEqual(self.client.post(url, HTTP_X_REPORT_OWNER=owner).status_code,405)
        self.client.force_login(self.buyer)
        self.assertEqual(self.client.get(url, HTTP_X_REPORT_OWNER=str(self.buyer.pk)).status_code,403)
        self.client.logout()
        self.assertEqual(self.client.get(url).status_code,401)
        self.fine_factory.assert_not_called()

    def test_state_persisted_order_and_capture_without_gateway(self):
        intent, order = self.start()
        url = self.url('fine_state', obligation_id=self.obligation_id)
        owner = str(self.producer.user_id)
        self.fine_factory.reset_mock()
        r = self.client.get(url, HTTP_X_REPORT_OWNER=owner)
        self.assertEqual(r.status_code,200,r.content)
        self.assertTrue(r.json()['enabled'])
        self.assertEqual(r.json()['intent']['intent_id'], intent)
        self.assertEqual(r.json()['order'],dict(order_id=order,status='PENDING',capture_status=None))
        self.assertNotIn('FINEORDER90',r.content.decode())
        self.fine_factory.assert_not_called()
        self.assertTrue(self.post('fine_confirm',order_id=order).json()['confirmed'])
        self.fine_factory.reset_mock()
        r = self.client.get(url, HTTP_X_REPORT_OWNER=owner)
        self.assertEqual(r.json()['order']['capture_status'],'CONFIRMED')
        self.assertNotIn('FINECAPTURE90',r.content.decode())
        self.fine_factory.assert_not_called()

    def test_fine_full_flow_and_idempotence(self):
        intent, order = self.start()
        self.assertEqual(self.fine_quote()['intent_id'], intent)
        self.assertEqual(self.post('fine_start', intent_id=intent).json()['order_id'], order)
        self.fine.create.assert_called_once()
        r = self.post('fine_confirm', order_id=order)
        self.assertEqual(r.status_code, 200, r.content)
        self.assertTrue(r.json()['confirmed'])
        self.assertNotIn('FINECAPTURE90', r.content.decode())
        self.assertTrue(self.post('fine_recover', order_id=order).json()['confirmed'])
        self.fine.capture.assert_called_once()

    def test_fine_timeout_read_only_recovery(self):
        _, order = self.start()
        self.fine.capture.side_effect = TimeoutError()
        self.assertEqual(self.post('fine_confirm', order_id=order).json()['status'], 'REVIEW_REQUIRED')
        self.assertEqual(self.post('fine_confirm', order_id=order).json()['status'], 'REVIEW_REQUIRED')
        self.completed = True
        self.assertTrue(self.post('fine_recover', order_id=order).json()['confirmed'])
        self.fine.capture.assert_called_once()

    def test_fine_disabled_or_wrong_role(self):
        with override_settings(PAYPAL_LIVE_ENABLED=False):
            self.assertEqual(self.post('fine_quote', {'expected_amount_clp':5000}, obligation_id=self.obligation_id).status_code,503)
        self.client.force_login(self.buyer)
        self.assertEqual(self.post('fine_quote', {'expected_amount_clp':5000}, obligation_id=self.obligation_id).status_code,403)
        self.fine_factory.assert_not_called()

    def test_fine_strict_payload_and_csrf(self):
        self.assertEqual(self.post('fine_quote', {'expected_amount_clp':5000,'merchant_id':'x'}, obligation_id=self.obligation_id).status_code,400)
        c=Client(enforce_csrf_checks=True); c.force_login(self.producer.user)
        self.assertEqual(c.post(self.url('fine_quote',obligation_id=self.obligation_id), data='{"expected_amount_clp":5000}', content_type='application/json').status_code,403)
        self.fine_factory.assert_not_called()

    def test_refund_admin_only_and_explicit_confirmation(self):
        self.assertEqual(self.post('refund_reserve', obligation_id=self.obligation_id).status_code,403)
        rid=self.reserve_refund()
        self.assertEqual(self.post('refund_process', {'confirm':False}, reservation_id=rid).status_code,400)
        self.refund_factory.assert_not_called()
        self.assertFalse(PayPalSubscriptionRefundExecution.objects.exists())

    def test_refund_confirmed_once(self):
        rid=self.reserve_refund()
        for _ in range(2):
            r=self.post('refund_process', {'confirm':True}, reservation_id=rid)
            self.assertEqual(r.status_code,200,r.content)
            self.assertTrue(r.json()['confirmed'])
        self.assertTrue(self.post('refund_recover',reservation_id=rid).json()['confirmed'])
        self.refund.submit.assert_called_once()

    def test_refund_pending_recovery(self):
        rid=self.reserve_refund()
        evidence=self.refund.lookup.return_value
        self.refund.lookup.return_value=dict(evidence,status='PENDING')
        self.assertFalse(self.post('refund_process',{'confirm':True},reservation_id=rid).json()['confirmed'])
        self.refund.lookup.return_value=evidence
        self.assertTrue(self.post('refund_recover',reservation_id=rid).json()['confirmed'])
        self.refund.submit.assert_called_once()

    def test_disabled_refund_and_anonymous(self):
        self.client.force_login(self.staff)
        with override_settings(PAYPAL_LIVE_REFUND_ADAPTER_ENABLED=False):
            self.assertEqual(self.post('refund_reserve',obligation_id=self.obligation_id).status_code,503)
        self.client.logout()
        self.assertEqual(self.post('refund_reserve',obligation_id=self.obligation_id).status_code,401)
        self.refund_factory.assert_not_called()
