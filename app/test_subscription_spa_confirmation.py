from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit
from django.test import RequestFactory, SimpleTestCase, override_settings
from . import views
from .webpay_reconciliation import OUTCOME_APPROVED, OUTCOME_ALREADY_FULFILLED

@override_settings(FRONTEND_URL="https://example.invalid/?keep=1&orden=old&profile=external")
class SubscriptionSpaConfirmationTests(SimpleTestCase):
    def setUp(self):
        self.request = RequestFactory().get('/pago/exito/?spa=1')
        self.order = SimpleNamespace(pk=17, buy_order='TEST-1')

    def check_redirect(self, result):
        self.assertEqual(result.status_code, 302)
        q = parse_qs(urlsplit(result['Location']).query)
        self.assertEqual(q, {'keep':['1'], 'pago':['exito'], 'orden':['TEST-1'], 'subscription_transaction':['17'], 'tab':['perfil'], 'profile_section':['membresias']})
        self.assertIn('no-store', result['Cache-Control'])

    def test_approved_and_repeated_return(self):
        for outcome in (OUTCOME_APPROVED, OUTCOME_ALREADY_FULFILLED):
            with self.subTest(outcome=outcome), patch('app.webpay_reconciliation.reconcile_webpay_return', return_value=SimpleNamespace(outcome=outcome, order=self.order, token='fake', response={})), patch('app.subscription_fulfillment.fulfill_subscription') as fulfill:
                self.check_redirect(views.exito(self.request))
                if outcome == OUTCOME_APPROVED:
                    fulfill.assert_called_once_with(self.order,'fake',{})
                else:
                    fulfill.assert_not_called()

    def test_failed_fulfillment_has_no_subscription_locator(self):
        with patch('app.webpay_reconciliation.reconcile_webpay_return', return_value=SimpleNamespace(outcome=OUTCOME_APPROVED, order=self.order, token='fake', response={})), patch('app.subscription_fulfillment.fulfill_subscription', side_effect=RuntimeError('simulated')):
            q=parse_qs(urlsplit(views.exito(self.request)['Location']).query)
            self.assertEqual(q['pago'], ['revision'])
            self.assertNotIn('subscription_transaction', q)

    def test_missing_order_is_not_approved(self):
        q=parse_qs(urlsplit(views._respuesta_retorno_webpay(self.request,'exito',membership=True)['Location']).query)
        self.assertEqual(q['pago'], ['revision'])
        self.assertNotIn('subscription_transaction', q)

    def test_non_spa_unchanged(self):
        self.assertIsNone(views._respuesta_retorno_webpay(RequestFactory().get('/pago/exito/'),'exito',membership=True,order=self.order))
