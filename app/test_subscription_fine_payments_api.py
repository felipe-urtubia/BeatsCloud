from datetime import timedelta
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from django.test import Client, TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from transbank.common.integration_type import IntegrationType

from .models import SubscriptionFinePayment
from . import test_subscription_breach_obligations as obligations
from . import test_subscription_fine_confirmation as fixtures
from .subscription_fine_checkout import TEST_PAYMENT_URL


@override_settings(SUBSCRIPTION_PENALTY_POLICY=obligations.POLICY,
    SUBSCRIPTION_FINE_PROCESSING_ENABLED=True, SUBSCRIPTION_FINE_SDK_TEST_ENABLED=True,
    TRANSBANK_INTEGRATION_TYPE=IntegrationType.TEST, TRANSBANK_COMMERCE_CODE='fine-confirm-test',
    TRANSBANK_API_KEY='fake-key', FRONTEND_URL='http://127.0.0.1:3000', SECURE_SSL_REDIRECT=False)
class FinePaymentApiTests(TransactionTestCase):
    setUp = fixtures.FineConfirmationTests.setUp
    make_report = fixtures.FineConfirmationTests.make_report
    register = fixtures.FineConfirmationTests.register

    def post(self, name, data, user=None, client=None, **headers):
        client = client or self.client
        user = user or self.producer.user
        client.force_login(user)
        return client.post(reverse(name), data, content_type='application/json',
            **dict(dict(HTTP_X_REPORT_OWNER=str(user.pk)), **headers))

    def ticket(self):
        response = self.client.post(reverse('api_subscription_fine_return'), {'token_ws': self.attempt.webpay_token})
        self.assertEqual(response.status_code, 303)
        self.assertNotIn(self.attempt.webpay_token, response['Location'])
        self.assertEqual(urlsplit(response['Location']).netloc, '127.0.0.1:3000')
        return parse_qs(urlsplit(response['Location']).query)['fine_ticket'][0]

    def test_anonymous(self):
        self.assertEqual(self.client.get(reverse('api_subscription_fine_payments'), {'resolution_id':self.resolution.pk}).status_code,401)

    def test_owner_header(self):
        self.assertEqual(self.post('api_subscription_fine_payments', {'resolution_id':self.resolution.pk,'accept':True}, HTTP_X_REPORT_OWNER='0').status_code,409)

    def test_artist_denied(self):
        self.assertEqual(self.post('api_subscription_fine_payments', {'resolution_id':self.resolution.pk,'accept':True}, user=self.artist.user).status_code,403)

    def test_read_no_token(self):
        self.client.force_login(self.producer.user)
        response=self.client.get(reverse('api_subscription_fine_payments'), {'resolution_id':self.resolution.pk}, HTTP_X_REPORT_OWNER=str(self.producer.user_id))
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.json()['attempt_id'],self.attempt.pk)
        self.assertNotContains(response,self.attempt.webpay_token)
        self.assertIn('no-store',response['Cache-Control'])
        self.factory.assert_not_called()

    def test_invalid_start(self):
        for data in ({'resolution_id':self.resolution.pk,'accept':False}, {'resolution_id':self.resolution.pk,'accept':True,'amount':1}, {'resolution_id':True,'accept':True}):
            self.assertEqual(self.post('api_subscription_fine_payments',data).status_code,400)

    def test_duplicate_start_no_token(self):
        with patch('app.subscription_fine_checkout._new_transaction') as provider:
            response=self.post('api_subscription_fine_payments',{'resolution_id':self.resolution.pk,'accept':True})
            self.assertEqual(response.status_code,200)
            self.assertNotIn('token',response.json())
            provider.assert_not_called()

    def test_return_read_only(self):
        self.ticket()
        self.factory.assert_not_called()
        self.attempt.refresh_from_db()
        self.assertEqual(self.attempt.status,'PENDING')

    def test_abort_return(self):
        response=self.client.post(reverse('api_subscription_fine_return'),{'TBK_TOKEN':'fake-abort'})
        self.assertEqual(response.status_code,303)
        self.assertIn('fine_return=review',response['Location'])
        self.assertNotIn('fake-abort',response['Location'])
        self.factory.assert_not_called()

    def test_signed_confirm_and_duplicate(self):
        ticket=self.ticket()
        for _ in range(2):
            response=self.post('api_subscription_fine_confirm',{'ticket':ticket})
            self.assertEqual(response.status_code,200)
            self.assertEqual(response.json()['status'],'AUTHORIZED')
        self.gateway.commit.assert_called_once_with(self.attempt.webpay_token)

    def test_bad_ticket(self):
        response=self.post('api_subscription_fine_confirm',{'ticket':self.ticket()+'x'})
        self.assertEqual(response.status_code,409)
        self.factory.assert_not_called()

    def test_csrf_required(self):
        client=Client(enforce_csrf_checks=True)
        response=self.post('api_subscription_fine_confirm',{'ticket':self.ticket()},client=client)
        self.assertEqual(response.status_code,403)
        self.factory.assert_not_called()

    def test_recover_status_only(self):
        SubscriptionFinePayment.objects.filter(pk=self.attempt.pk).update(updated_at=timezone.now()-timedelta(minutes=16))
        with patch('app.subscription_fine_recovery._new_transaction') as provider:
            provider.return_value.status.return_value=self.response
            response=self.post('api_subscription_fine_recover',{'attempt_id':self.attempt.pk})
            self.assertEqual(response.status_code,200)
            self.assertEqual(response.json()['status'],'AUTHORIZED')
            provider.return_value.status.assert_called_once_with(self.attempt.webpay_token)
            provider.return_value.commit.assert_not_called()

    def test_live_disabled(self):
        ticket=self.ticket()
        with self.settings(TRANSBANK_INTEGRATION_TYPE=IntegrationType.LIVE):
            self.assertEqual(self.post('api_subscription_fine_confirm',{'ticket':ticket}).status_code,409)
        self.factory.assert_not_called()

    def test_start_new_reservation(self):
        # Use a second resolution by cancelling the fixture through verified recovery.
        SubscriptionFinePayment.objects.filter(pk=self.attempt.pk).update(updated_at=timezone.now()-timedelta(minutes=16))
        with patch('app.subscription_fine_recovery._new_transaction') as provider:
            provider.return_value.status.return_value={**self.response,'status':'FAILED','response_code':-1,'authorization_code':''}
            self.assertEqual(self.post('api_subscription_fine_recover',{'attempt_id':self.attempt.pk}).json()['status'],'CANCELLED')
        with patch('app.subscription_fine_checkout._new_transaction') as provider:
            provider.return_value.create.return_value={'url':TEST_PAYMENT_URL,'token':'new-fine-token'}
            response=self.post('api_subscription_fine_payments',{'resolution_id':self.resolution.pk,'accept':True})
            self.assertEqual(response.status_code,200,response.content)
            self.assertEqual(response.json()['token'],'new-fine-token')
            self.assertEqual(provider.return_value.create.call_args.args[3],'http://127.0.0.1:3000/api/subscription-fine-payments/return/')
