from datetime import timedelta
from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.db import connection
from django.test import TransactionTestCase, override_settings
from django.utils import timezone
from transbank.common.integration_type import IntegrationType

from .models import SubscriptionFinePayment, WebpayTransaction
from . import test_subscription_breach_obligations as fixtures
from .subscription_fine_checkout import start_test_fine_payment, TEST_PAYMENT_URL
from .subscription_fine_confirmation import confirm_test_fine_payment


@override_settings(
    SUBSCRIPTION_PENALTY_POLICY=fixtures.POLICY,
    SUBSCRIPTION_FINE_PROCESSING_ENABLED=True,
    SUBSCRIPTION_FINE_SDK_TEST_ENABLED=True,
    TRANSBANK_INTEGRATION_TYPE=IntegrationType.TEST,
    TRANSBANK_COMMERCE_CODE='fine-confirm-test',
    TRANSBANK_API_KEY='fake-key',
)
class FineConfirmationTests(TransactionTestCase):
    make_report = fixtures.SubscriptionBreachObligationTests.make_report
    register = fixtures.SubscriptionBreachObligationTests.register

    def setUp(self):
        fixtures.SubscriptionBreachObligationTests.setUp(self)
        self.resolution, _ = self.register()
        with patch('app.subscription_fine_checkout._new_transaction') as factory:
            factory.return_value.create.return_value = {'url': TEST_PAYMENT_URL, 'token': 'fine-confirm-token'}
            result = start_test_fine_payment(resolution_id=self.resolution.pk, payer_id=self.producer.user_id,
                return_url='http://127.0.0.1:8000/api/subscription-fine-payments/return/')
        self.attempt = SubscriptionFinePayment.objects.get(pk=result.attempt_id)
        patcher = patch('app.subscription_fine_confirmation._new_transaction')
        self.factory = patcher.start()
        self.addCleanup(patcher.stop)
        self.gateway = self.factory.return_value
        self.response = dict(buy_order=self.attempt.buy_order, session_id=self.attempt.session_id,
            amount=1000, status='AUTHORIZED', response_code=0, authorization_code='ABC123')
        self.gateway.commit.return_value = self.response

    def confirm(self, **changes):
        return confirm_test_fine_payment(**dict(dict(attempt_id=self.attempt.pk,
            payer_id=self.producer.user_id, token=self.attempt.webpay_token), **changes))

    def state(self, attempt, fine):
        self.attempt.refresh_from_db()
        self.resolution.refresh_from_db()
        self.assertEqual(self.attempt.status, attempt)
        self.assertEqual(self.resolution.fine_status, fine)
        self.assertEqual(self.resolution.refund_status, 'PENDING')
        self.assertEqual(WebpayTransaction.objects.count(), 1)

    def test_success_durable_claim_and_duplicate(self):
        def commit(token):
            self.assertFalse(connection.in_atomic_block)
            self.state('REVIEW_REQUIRED', 'REVIEW_REQUIRED')
            return self.response
        self.gateway.commit.side_effect = commit
        self.assertEqual(self.confirm(), 'AUTHORIZED')
        self.state('AUTHORIZED', 'CONFIRMED')
        self.assertEqual(self.attempt.provider_authorization_code, 'ABC123')
        self.assertEqual(self.attempt.authorized_at, self.resolution.fine_confirmed_at)
        self.assertEqual(self.confirm(), 'AUTHORIZED')
        self.gateway.commit.assert_called_once_with(self.attempt.webpay_token)
        self.gateway.refund.assert_not_called()

    def test_timeout_no_retry(self):
        self.gateway.commit.side_effect = TimeoutError()
        self.assertEqual(self.confirm(), 'REVIEW_REQUIRED')
        self.assertEqual(self.confirm(), 'REVIEW_REQUIRED')
        self.state('REVIEW_REQUIRED', 'REVIEW_REQUIRED')
        self.gateway.commit.assert_called_once()

    def test_wrong_amount(self):
        self.response['amount'] = 1
        self.assertEqual(self.confirm(), 'REVIEW_REQUIRED')
        self.state('REVIEW_REQUIRED', 'REVIEW_REQUIRED')

    def test_wrong_order(self):
        self.response['buy_order'] = 'wrong'
        self.assertEqual(self.confirm(), 'REVIEW_REQUIRED')
        self.state('REVIEW_REQUIRED', 'REVIEW_REQUIRED')

    def test_wrong_session(self):
        self.response['session_id'] = 'wrong'
        self.assertEqual(self.confirm(), 'REVIEW_REQUIRED')

    def test_missing_code(self):
        self.response.pop('authorization_code')
        self.assertEqual(self.confirm(), 'REVIEW_REQUIRED')

    def test_rejected_stays_review(self):
        self.response.update(status='FAILED', response_code=-1)
        self.assertEqual(self.confirm(), 'REVIEW_REQUIRED')
        self.state('REVIEW_REQUIRED', 'REVIEW_REQUIRED')

    def test_wrong_token(self):
        with self.assertRaises(ValidationError):
            self.confirm(token='wrong')
        self.factory.assert_not_called()
        self.state('PENDING', 'PENDING')

    def test_wrong_owner(self):
        with self.assertRaises(ValidationError):
            self.confirm(payer_id=self.artist.user_id)
        self.factory.assert_not_called()

    def test_live_blocked(self):
        with self.settings(TRANSBANK_INTEGRATION_TYPE=IntegrationType.LIVE):
            with self.assertRaises(ValidationError):
                self.confirm()
        self.factory.assert_not_called()

    def test_other_merchant(self):
        with self.settings(TRANSBANK_COMMERCE_CODE='other'):
            with self.assertRaises(ValidationError):
                self.confirm()
        self.factory.assert_not_called()

    def test_disabled(self):
        with self.settings(SUBSCRIPTION_FINE_PROCESSING_ENABLED=False):
            with self.assertRaises(ValidationError):
                self.confirm()
        self.factory.assert_not_called()

    def test_expired(self):
        future = timezone.now() + timedelta(days=8)
        with patch('django.utils.timezone.now', return_value=future):
            self.assertEqual(self.confirm(), 'REVIEW_REQUIRED')
        self.factory.assert_not_called()
        self.state('REVIEW_REQUIRED', 'REVIEW_REQUIRED')
