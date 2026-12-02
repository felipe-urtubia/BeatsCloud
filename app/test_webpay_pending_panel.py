from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch
import json

from django.contrib.auth.models import AnonymousUser
from django.test import RequestFactory, SimpleTestCase
from django.urls import resolve
from .webpay_pending_api import pending_webpay_api
from .api_shim import pago_cancel_api


class PendingWebpayPanelTests(SimpleTestCase):
    def setUp(self):
        self.factory = RequestFactory()
        self.user = SimpleNamespace(pk=3, is_authenticated=True, is_active=True)

    def request(self, owner='3'):
        req = self.factory.get('/api/pago/pendientes/', HTTP_X_BEATSCLOUD_OWNER=owner)
        req.user = self.user
        return req

    def test_route_exists(self):
        self.assertEqual(resolve('/api/pago/pendientes/').url_name, 'api_webpay_pending')

    def test_anonymous_rejected(self):
        req = self.request()
        req.user = AnonymousUser()
        self.assertEqual(pending_webpay_api(req).status_code, 401)

    def test_wrong_owner_no_database(self):
        self.assertEqual(pending_webpay_api(self.request('4')).status_code, 409)

    def test_only_private_projection_no_token(self):
        row = SimpleNamespace(pk=20, buy_order='test-order', amount=Decimal('21420'),
            status='PENDING', suscripcion_id=None, timestamp=datetime.now(timezone.utc),
            webpay_token='not-exposed', session_id='not-exposed')
        with patch('app.webpay_pending_api.Usuario.objects.filter') as profiles, \
             patch('app.webpay_pending_api.WebpayTransaction.objects.filter') as tx:
            profiles.return_value.exists.return_value=True
            tx.return_value.order_by.return_value.__getitem__.return_value=[row]
            r = pending_webpay_api(self.request())
        self.assertEqual(r.status_code, 200)
        self.assertEqual(tx.call_args.kwargs['user_id'],3)
        self.assertFalse(tx.call_args.kwargs['archived_for_review'])
        self.assertTrue(tx.call_args.kwargs['fulfilled_at__isnull'])
        data=json.loads(r.content)
        self.assertEqual(data['orders'][0]['id'],20)
        self.assertNotIn('not-exposed',r.content.decode())
        self.assertIn('no-store',r['Cache-Control'])

    def test_post_wrong_owner_never_queries_database(self):
        req = self.factory.post('/api/pago/cancelar/20/',HTTP_X_BEATSCLOUD_OWNER='4')
        req.user=self.user
        self.assertEqual(pago_cancel_api(req,20).status_code,409)
