import unittest
from types import SimpleNamespace as NS
from unittest.mock import patch
from .academic_sandbox_runtime import academic_sandbox_allowed, FRONT, HOST
from .academic_sandbox_settings import BLOCKED_FLAGS
from app.paypal_academic_evidence import academic_track_ids, academic_active_plan_ids


def sample():
    return NS(BEATSCLOUD_ACADEMIC_SANDBOX=True, DEBUG=False, PAYPAL_SANDBOX_ENABLED=True,
        TRANSBANK_INTEGRATION_TYPE='TEST', FRONTEND_URL=FRONT, BEATSCLOUD_ACADEMIC_RENDER_HOST=HOST,
        SESSION_COOKIE_SECURE=True, CSRF_COOKIE_SECURE=True,
        PAYPAL_SANDBOX_CLIENT_ID='fake-client', PAYPAL_SANDBOX_CLIENT_SECRET='fake-secret',
        PAYPAL_SANDBOX_MERCHANT_ID='fake-merchant', PAYPAL_SANDBOX_CLP_PER_USD='1000',
        PAYPAL_SANDBOX_RETURN_URL=FRONT+'/?tab=carrito&paypal_demo=return',
        PAYPAL_SANDBOX_CANCEL_URL=FRONT+'/?tab=carrito&paypal_demo=cancel')


class AcademicRuntimeTests(unittest.TestCase):
    def reject(self, **kw):
        s=sample(); vars(s).update(kw); self.assertFalse(academic_sandbox_allowed(s,webpay_test='TEST'))
    def test_ready(self): self.assertTrue(academic_sandbox_allowed(sample(),webpay_test='TEST'))
    def test_mode_off(self): self.reject(BEATSCLOUD_ACADEMIC_SANDBOX=False)
    def test_debug(self): self.reject(DEBUG=True)
    def test_sandbox_off(self): self.reject(PAYPAL_SANDBOX_ENABLED=False)
    def test_webpay_live(self): self.reject(TRANSBANK_INTEGRATION_TYPE='LIVE')
    def test_webpay_unknown(self): self.assertFalse(academic_sandbox_allowed(sample(),webpay_test=None))
    def test_origins(self):
        self.reject(FRONTEND_URL='https://else.example'); self.reject(BEATSCLOUD_ACADEMIC_RENDER_HOST='other.onrender.com')
    def test_cookie(self):
        self.reject(SESSION_COOKIE_SECURE=False); self.reject(CSRF_COOKIE_SECURE=False)
    def test_live_flags(self):
        for flag in BLOCKED_FLAGS:
            with self.subTest(flag=flag): self.reject(**{flag:True})
    def test_live_credentials(self):
        for field in ('PAYPAL_LIVE_CLIENT_ID','PAYPAL_LIVE_CLIENT_SECRET','PAYPAL_LIVE_MERCHANT_ID'):
            self.reject(**{field:'fake-live'})
    def test_credentials(self):
        self.reject(PAYPAL_SANDBOX_CLIENT_ID=''); self.reject(PAYPAL_SANDBOX_CLIENT_SECRET='fake-client'); self.reject(PAYPAL_SANDBOX_MERCHANT_ID='invalid merchant')
    def test_callback(self):
        self.reject(PAYPAL_SANDBOX_RETURN_URL='https://else.example/'); self.reject(PAYPAL_SANDBOX_CANCEL_URL=FRONT+'/')
    def test_rate(self): self.reject(PAYPAL_SANDBOX_CLP_PER_USD='0')
    def test_track_projection(self):
        rows=[dict(kind='CART',lines=[dict(track_id=5),dict(track_id=6)]),dict(kind='CART',lines=[dict(track_id=5)]),dict(kind='SUBSCRIPTION',subscription_id=5,active=True)]
        with patch('app.paypal_academic_evidence.academic_orders_for',return_value=rows) as f:
            self.assertEqual(academic_track_ids('owner'),{5,6}); f.assert_called_once_with('owner',now=None)
    def test_plan_projection(self):
        rows=[dict(kind='SUBSCRIPTION',subscription_id=5,active=True),dict(kind='SUBSCRIPTION',subscription_id=6,active=False),dict(kind='CART',lines=[dict(track_id=6)])]
        with patch('app.paypal_academic_evidence.academic_orders_for',return_value=rows): self.assertEqual(academic_active_plan_ids('owner'),{5})
    def test_empty(self):
        with patch('app.paypal_academic_evidence.academic_orders_for',return_value=[]):
            self.assertEqual(academic_track_ids('owner'),set()); self.assertEqual(academic_active_plan_ids('owner'),set())
