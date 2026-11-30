from datetime import timedelta
from urllib.parse import parse_qs, urlsplit
from django.test import TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from transbank.common.integration_type import IntegrationType
from . import test_subscription_fine_live as fixtures
from . import test_subscription_breach_obligations as obligations
from .models import SubscriptionFinePayment

@override_settings(SUBSCRIPTION_PENALTY_POLICY=obligations.POLICY,
    SUBSCRIPTION_FINE_PROCESSING_ENABLED=True, SUBSCRIPTION_FINE_SDK_LIVE_ENABLED=True,
    SUBSCRIPTION_FINE_LIVE_APPROVED=True, SUBSCRIPTION_FINE_SDK_TEST_ENABLED=False,
    TRANSBANK_INTEGRATION_TYPE=IntegrationType.LIVE, TRANSBANK_COMMERCE_CODE='fine-live-fixture',
    TRANSBANK_API_KEY='fake-live-key-only', FRONTEND_URL='https://example.invalid', SECURE_SSL_REDIRECT=False)
class FineLiveApiTests(TransactionTestCase):
    setUp=fixtures.FineLiveTests.setUp
    make_report=fixtures.FineLiveTests.make_report
    register=fixtures.FineLiveTests.register
    start=fixtures.FineLiveTests.start
    started=fixtures.FineLiveTests.started

    def post(self, name, data):
        self.client.force_login(self.producer.user)
        return self.client.post(reverse(name), data, content_type='application/json', HTTP_X_REPORT_OWNER=str(self.producer.user_id))

    def payload(self):
        return {'resolution_id':self.resolution.pk,'accept':True,'environment':'LIVE','amount_clp':1000}

    def availability(self):
        self.client.force_login(self.producer.user)
        return self.client.get(reverse('api_subscription_fine_payments'), {'resolution_id':self.resolution.pk}, HTTP_X_REPORT_OWNER=str(self.producer.user_id)).json()

    def ticket(self, attempt):
        response=self.client.post(reverse('api_subscription_fine_return'),{'token_ws':attempt.webpay_token})
        self.assertEqual(response.status_code,303)
        self.assertNotIn(attempt.webpay_token,response['Location'])
        return parse_qs(urlsplit(response['Location']).query)['fine_ticket'][0]

    def test_live_availability_and_disabled(self):
        self.assertTrue(self.availability()['enabled'])
        with self.settings(SUBSCRIPTION_FINE_LIVE_APPROVED=False):
            self.assertFalse(self.availability()['enabled'])
        self.checkout.assert_not_called()

    def test_legacy_or_wrong_amount_or_environment_denied(self):
        for data in ({'resolution_id':self.resolution.pk,'accept':True}, {**self.payload(),'amount_clp':1}, {**self.payload(),'environment':'TEST'}):
            self.assertEqual(self.post('api_subscription_fine_payments',data).status_code,409)
        self.checkout.assert_not_called()
        self.assertFalse(SubscriptionFinePayment.objects.exists())

    def test_flags_block_live_start(self):
        with self.settings(SUBSCRIPTION_FINE_LIVE_APPROVED=False):
            self.assertEqual(self.post('api_subscription_fine_payments',self.payload()).status_code,409)
        self.checkout.assert_not_called()

    def test_live_start_and_duplicate(self):
        first=self.post('api_subscription_fine_payments',self.payload())
        self.assertEqual(first.status_code,200,first.content)
        self.assertEqual(first.json()['environment'],'LIVE')
        self.assertEqual(first.json()['url'],fixtures.LIVE_PAYMENT_URL)
        second=self.post('api_subscription_fine_payments',self.payload())
        self.assertEqual(second.status_code,200)
        self.assertNotIn('token',second.json())
        self.checkout.return_value.create.assert_called_once()

    def test_live_return_and_confirmation(self):
        attempt=self.started()
        ticket=self.ticket(attempt)
        self.confirmation.assert_not_called()
        self.confirmation.return_value.commit.return_value=self.response
        for _ in range(2):
            response=self.post('api_subscription_fine_confirm',{'ticket':ticket})
            self.assertEqual(response.status_code,200,response.content)
            self.assertEqual((response.json()['status'],response.json()['environment']),('AUTHORIZED','LIVE'))
        self.confirmation.return_value.commit.assert_called_once()

    def test_live_recovery_only_status(self):
        attempt=self.started()
        SubscriptionFinePayment.objects.filter(pk=attempt.pk).update(updated_at=timezone.now()-timedelta(minutes=16))
        self.recovery.return_value.status.return_value=self.response
        response=self.post('api_subscription_fine_recover',{'attempt_id':attempt.pk})
        self.assertEqual(response.status_code,200,response.content)
        self.assertEqual((response.json()['status'],response.json()['environment']),('AUTHORIZED','LIVE'))
        self.recovery.return_value.status.assert_called_once()
        self.recovery.return_value.commit.assert_not_called()

    def test_insecure_live_return_denied(self):
        attempt=self.started()
        with self.settings(FRONTEND_URL='http://localhost:3000'):
            response=self.client.post(reverse('api_subscription_fine_return'),{'token_ws':attempt.webpay_token})
            self.assertEqual(response.status_code,503)
            self.assertFalse(self.availability()['enabled'])
        self.confirmation.assert_not_called()
