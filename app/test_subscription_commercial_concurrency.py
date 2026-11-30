"""Independent PostgreSQL sessions, with an in-flight simulated provider call."""
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from unittest.mock import patch

from django.db import connections
from django.test import TransactionTestCase, override_settings
from transbank.common.integration_type import IntegrationType

from . import test_subscription_fine_checkout as checkout
from . import test_subscription_fine_confirmation as confirmation
from . import test_subscription_fine_recovery as recovery
from . import test_subscription_refund_live as refunds
from . import test_subscription_breach_obligations as fixtures
from .models import SubscriptionFinePayment, WebpayTransaction


def independent(operation):
    # Django connections are thread-local; always close worker connections.
    connections.close_all()
    try:
        return operation()
    finally:
        connections.close_all()


class ConcurrentOperations:
    def overlap(self, operation, competing, provider, response):
        entered, release = Event(), Event()
        timed_out = Event()

        def blocked(*args, **kwargs):
            entered.set()
            if not release.wait(20):
                timed_out.set()
                raise TimeoutError("Simulated provider barrier timed out")
            return response

        provider.side_effect = blocked
        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(independent, operation)
            try:
                self.assertTrue(entered.wait(10), "First request never reached provider")
                second = pool.submit(independent, competing)
                other = second.result(timeout=10)
            finally:
                release.set()
            result = first.result(timeout=10)
        self.assertFalse(timed_out.is_set())
        return result, other


@override_settings(
    SUBSCRIPTION_PENALTY_POLICY=fixtures.POLICY,
    SUBSCRIPTION_FINE_PROCESSING_ENABLED=True,
    SUBSCRIPTION_FINE_SDK_TEST_ENABLED=True,
    TRANSBANK_INTEGRATION_TYPE=IntegrationType.TEST,
    TRANSBANK_COMMERCE_CODE="fine-start-test",
    TRANSBANK_API_KEY="fake-key",
)
class ConcurrentFineStartTests(ConcurrentOperations, TransactionTestCase):
    setUp = checkout.FineCheckoutTests.setUp
    make_report = checkout.FineCheckoutTests.make_report
    register = checkout.FineCheckoutTests.register
    start = checkout.FineCheckoutTests.start

    def test_concurrent_start_creates_one_attempt(self):
        first, second = self.overlap(self.start, self.start, self.gateway.create,
            {"url": checkout.TEST_PAYMENT_URL, "token": "fine-fake-token"})
        self.assertEqual(first.status, "PENDING")
        self.assertEqual(second.status, "STARTING")
        self.assertEqual(first.attempt_id, second.attempt_id)
        self.assertEqual((second.url, second.token), ("", ""))
        self.assertEqual(SubscriptionFinePayment.objects.count(), 1)
        self.assertEqual(WebpayTransaction.objects.count(), 1)
        self.gateway.create.assert_called_once()
        self.gateway.commit.assert_not_called()


@override_settings(
    SUBSCRIPTION_PENALTY_POLICY=fixtures.POLICY,
    SUBSCRIPTION_FINE_PROCESSING_ENABLED=True,
    SUBSCRIPTION_FINE_SDK_TEST_ENABLED=True,
    TRANSBANK_INTEGRATION_TYPE=IntegrationType.TEST,
    TRANSBANK_COMMERCE_CODE="fine-confirm-test",
    TRANSBANK_API_KEY="fake-key",
)
class ConcurrentFineConfirmationTests(ConcurrentOperations, TransactionTestCase):
    setUp = recovery.FineRecoveryTests.setUp
    make_report = confirmation.FineConfirmationTests.make_report
    register = confirmation.FineConfirmationTests.register
    confirm = confirmation.FineConfirmationTests.confirm
    state = confirmation.FineConfirmationTests.state
    age = recovery.FineRecoveryTests.age
    recover = recovery.FineRecoveryTests.recover
    uncertain = recovery.FineRecoveryTests.uncertain

    def test_concurrent_confirm_only_commits_once(self):
        first, second = self.overlap(self.confirm, self.confirm, self.gateway.commit, self.response)
        self.assertEqual((first, second), ("AUTHORIZED", "REVIEW_REQUIRED"))
        self.state("AUTHORIZED", "CONFIRMED")
        self.gateway.commit.assert_called_once()
        self.query_factory.assert_not_called()

    def test_concurrent_recovery_respects_cooldown(self):
        self.uncertain()
        first, second = self.overlap(self.recover, self.recover, self.query.status, self.response)
        self.assertEqual((first, second), ("AUTHORIZED", "REVIEW_REQUIRED"))
        self.state("AUTHORIZED", "CONFIRMED")
        self.query.status.assert_called_once()
        self.query.commit.assert_not_called()
        self.gateway.commit.assert_called_once()


@override_settings(
    SUBSCRIPTION_PENALTY_POLICY=refunds.fixtures.POLICY,
    SUBSCRIPTION_REFUND_PROCESSING_ENABLED=True,
    SUBSCRIPTION_REFUND_SDK_LIVE_ENABLED=True,
    SUBSCRIPTION_REFUND_LIVE_APPROVED=True,
    TRANSBANK_INTEGRATION_TYPE=IntegrationType.LIVE,
    TRANSBANK_COMMERCE_CODE="live-refund-fixture",
    TRANSBANK_API_KEY="fake-live-key-only",
)
class ConcurrentRefundTests(ConcurrentOperations, TransactionTestCase):
    setUp = refunds.RefundLiveTests.setUp
    make_report = refunds.RefundLiveTests.make_report
    register = refunds.RefundLiveTests.register
    prepare = refunds.RefundLiveTests.prepare
    state = refunds.RefundLiveTests.state
    process = refunds.RefundLiveTests.process

    def test_concurrent_live_refund_only_requests_once(self):
        with patch(refunds.FACTORY, return_value=self.gateway) as factory:
            first, second = self.overlap(self.process, self.process, self.gateway.refund,
                {"type": "NULLIFIED", "response_code": 0, "nullified_amount": 15000,
                 "balance": 0, "authorization_code": "123456"})
            self.assertEqual((first, second), ("CONFIRMED", "PROCESSING"))
            factory.assert_called_once()
        self.state("CONFIRMED")
        self.gateway.refund.assert_called_once_with(self.payment.webpay_token, 15000)
        self.assertEqual(self.gateway.status.call_count, 2)
        self.gateway.commit.assert_not_called()
