"""Private LIVE endpoints with simulated HTTP and real local transactions."""
import json
from django.test import Client, TransactionTestCase, override_settings
from django.urls import reverse
from . import test_paypal_live_delivery as fixtures
from .models import PaymentAttempt, PaymentOrder, Licencia
from .payment_orders import cancel_unstarted_order
from .subscription_quotes import create_quote
from .subscription_membership import active_subscription_ids


@override_settings(PAYPAL_LIVE_ENABLED=True, PAYPAL_LIVE_CONFIG_READY=True,
    PAYPAL_LIVE_CHECKOUT_ADAPTER_ENABLED=True, PAYPAL_COMMERCIAL_FULFILLMENT_ENABLED=True,
    PAYPAL_SUBSCRIPTION_ACTIVATION_ENABLED=True, PAYPAL_SANDBOX_ENABLED=False,
    PAYPAL_LIVE_MERCHANT_ID='MERCHANT90', PAYPAL_LIVE_CLIENT_ID='fake-live-client',
    PAYPAL_LIVE_CLIENT_SECRET='fake-live-secret', PAYPAL_LIVE_CLP_PER_USD='1000',
    PAYPAL_LIVE_RETURN_URL='https://example.com/return', PAYPAL_LIVE_CANCEL_URL='https://example.com/cancel',
    PAYPAL_SANDBOX_CLIENT_ID='fake-test-client', PAYPAL_SANDBOX_CLIENT_SECRET='fake-test-secret',
    LICENSE_SIGNING_KEY='ddpb90-live-delivery-fixture-key-2026', LICENSE_SIGNING_KEY_FALLBACKS=())
class PayPalLiveAPITests(TransactionTestCase):
    cart = fixtures.PayPalLiveDeliveryTests.cart
    subscription = fixtures.PayPalLiveDeliveryTests.subscription
    raw = fixtures.PayPalLiveDeliveryTests.raw
    http = fixtures.PayPalLiveDeliveryTests.http
    current = fixtures.PayPalLiveDeliveryTests.current
    assert_no_delivery = fixtures.PayPalLiveDeliveryTests.assert_no_delivery
    assert_cart_delivered = fixtures.PayPalLiveDeliveryTests.assert_cart_delivered

    def setUp(self):
        fixtures.PayPalLiveDeliveryTests.setUp(self)
        self.client.force_login(self.buyer)

    def url(self, name, **kwargs):
        return reverse('api_ddpb90_live_'+name, kwargs=kwargs)

    def post(self, name, data=None, **kwargs):
        return self.client.post(self.url(name, **kwargs), data=json.dumps({} if data is None else data),
            content_type='application/json')

    def order_post(self, name, data=None):
        return self.post(name, data, order_id=self.order.public_id)

    def status(self):
        return self.client.get(self.url('status', order_id=self.order.public_id))

    def begin(self):
        q=self.order_post('quote'); self.assertEqual(q.status_code,200,q.content)
        self.assertNotIn('merchant',q.json()); self.assertNotIn('buyer',q.json())
        r=self.order_post('start',{'quote_token':q.json()['quote_token']})
        self.assertEqual(r.status_code,201,r.content)
        return self.current()

    def test_cart_full_flow(self):
        a=self.begin(); self.state='APPROVED'
        r=self.post('confirm',attempt_id=a.public_id); self.assertEqual(r.status_code,200,r.content)
        self.assertTrue(r.json()['fulfilled']); self.assert_cart_delivered(a)
        before=list(self.calls)
        self.assertEqual(self.post('confirm',attempt_id=a.public_id).json(),r.json())
        self.assertEqual(self.calls,before)

    def test_subscription_reserve_and_activate(self):
        cancel_unstarted_order(buyer_id=self.buyer.pk,public_id=self.order.public_id)
        r=self.post('reserve',{'kind':'SUBSCRIPTION','subscription_id':self.plan.pk,
            'quote_token':create_quote(self.buyer.pk,self.plan)['quote_token']})
        self.assertEqual(r.status_code,201,r.content)
        self.order=PaymentOrder.objects.get(public_id=r.json()['order_id'])
        a=self.begin(); self.state='APPROVED'
        r=self.post('confirm',attempt_id=a.public_id); self.assertEqual(r.status_code,200,r.content)
        self.assertTrue(r.json()['fulfilled']); self.assertEqual(active_subscription_ids(self.buyer.pk),[self.plan.pk])

    def test_reserve_cart_and_cancel_without_http(self):
        cancel_unstarted_order(buyer_id=self.buyer.pk,public_id=self.order.public_id)
        r=self.post('reserve',{'kind':'CART','expected_amount_clp':1190})
        self.assertEqual(r.status_code,201,r.content)
        self.order=PaymentOrder.objects.get(public_id=r.json()['order_id'])
        with override_settings(PAYPAL_LIVE_ENABLED=False):
            r=self.order_post('cancel'); self.assertEqual(r.status_code,200,r.content)
        self.assertEqual(r.json()['status'],'CANCELLED'); self.request.assert_not_called()

    def test_disabled_and_availability(self):
        with override_settings(PAYPAL_LIVE_ENABLED=False):
            r=self.client.get(self.url('availability')); self.assertEqual(r.status_code,200)
            self.assertFalse(r.json()['available'])
            self.assertEqual(self.order_post('quote').status_code,503)
            self.assertEqual(self.post('reserve',{'kind':'CART','expected_amount_clp':1190}).status_code,503)
        self.request.assert_not_called()

    def test_anonymous_and_producer(self):
        self.client.logout()
        self.assertEqual(self.status().status_code,401)
        self.client.force_login(self.plan.user.user)
        self.assertEqual(self.status().status_code,403)
        self.assertEqual(self.order_post('quote').status_code,403)
        self.request.assert_not_called()

    def test_owner_isolation(self):
        a=self.begin(); before=list(self.calls)
        self.client.force_login(self.other)
        self.assertEqual(self.status().status_code,404)
        self.assertEqual(self.order_post('quote').status_code,404)
        self.assertEqual(self.post('confirm',attempt_id=a.public_id).status_code,404)
        self.assertEqual(self.post('recover',attempt_id=a.public_id).status_code,404)
        self.assertEqual(self.calls,before)

    def test_browser_owner_binding(self):
        wrong = {'HTTP_X_BEATSCLOUD_OWNER': str(self.other.pk)}
        right = {'HTTP_X_BEATSCLOUD_OWNER': str(self.buyer.pk)}
        path = self.url('status', order_id=self.order.public_id)
        self.assertEqual(self.client.get(path, **wrong).status_code, 403)
        self.assertEqual(self.client.get(path, **right).status_code, 200)
        reserve = self.url('reserve')
        body = json.dumps({'kind':'CART','expected_amount_clp':1190})
        self.assertEqual(self.client.post(reserve,data=body,content_type='application/json',**wrong).status_code,403)
        self.assertEqual(self.client.post(self.url('quote',order_id=self.order.public_id),data='{}',content_type='application/json',**wrong).status_code,403)
        self.assertEqual(self.client.post(self.url('quote',order_id=self.order.public_id),data='{}',content_type='application/json',**right).status_code,200)
        self.assertEqual(PaymentAttempt.objects.count(),0)
        self.request.assert_not_called()

    def test_strict_input_and_method(self):
        path=self.url('quote',order_id=self.order.public_id)
        for body in ('{"x":1,"x":2}', '[]','{"amount_minor":1}','{'):
            self.assertEqual(self.client.post(path,data=body,content_type='application/json').status_code,400)
        self.assertEqual(self.client.get(path).status_code,405)
        self.assertEqual(self.client.post(path+'?x=1',data='{}',content_type='application/json').status_code,400)
        self.request.assert_not_called()

    def test_csrf(self):
        c=Client(enforce_csrf_checks=True); c.force_login(self.buyer)
        path=self.url('quote',order_id=self.order.public_id)
        self.assertEqual(c.post(path,data='{}',content_type='application/json').status_code,403)
        r=c.get(self.url('availability')); self.assertEqual(r.status_code,200)
        from django.conf import settings
        token=c.cookies[settings.CSRF_COOKIE_NAME].value
        self.assertEqual(c.post(path,data='{}',content_type='application/json',HTTP_X_CSRFTOKEN=token).status_code,200)
        self.request.assert_not_called()

    def test_status_private_read_only_when_disabled(self):
        a=self.begin(); before=list(self.calls)
        with override_settings(PAYPAL_LIVE_ENABLED=False):
            r=self.status(); self.assertEqual(r.status_code,200)
        self.assertEqual(r.json()['attempt']['attempt_id'],str(a.public_id))
        self.assertNotIn('ORDER90',r.content.decode()); self.assertNotIn('merchant',r.content.decode())
        self.assertIn('no-store',r['Cache-Control']); self.assertEqual(self.calls,before)
        self.assertEqual(self.current().status,'PENDING')

    def test_uncertain_capture_recover_no_second_charge(self):
        a=self.begin(); self.state='APPROVED'; self.fail_capture=True
        self.assertEqual(self.post('confirm',attempt_id=a.public_id).status_code,409)
        self.assert_no_delivery()
        r=self.post('recover',attempt_id=a.public_id); self.assertEqual(r.status_code,200,r.content)
        self.assertTrue(r.json()['fulfilled']); self.assert_cart_delivered(a)

    def test_uncertain_creation_visible_without_recreation(self):
        q=self.order_post('quote').json()['quote_token']; self.fail_create=True
        self.assertEqual(self.order_post('start',{'quote_token':q}).status_code,409)
        r=self.status(); self.assertEqual(r.status_code,200); self.assertEqual(r.json()['attempt']['status'],'REVIEW_REQUIRED')
        self.assertEqual(self.order_post('start',{'quote_token':q}).status_code,409)
        self.assertEqual(PaymentAttempt.objects.count(),1); self.assertEqual(len(self.calls),1)
