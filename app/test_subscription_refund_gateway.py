"""SDK adapter unit tests and PostgreSQL integration with fake SDK responses."""
from unittest.mock import Mock, patch
from django.core.exceptions import ValidationError
from django.test import SimpleTestCase, TransactionTestCase, override_settings
from transbank.common.integration_type import IntegrationType

from .subscription_refund_gateway import (
    TestWebpayRefundGateway, process_webpay_test_refund,
    reconcile_webpay_test_refund,
)
from . import test_subscription_refunds as fixtures

FACTORY = "app.subscription_refund_gateway._new_transaction"


@override_settings(SUBSCRIPTION_REFUND_PROCESSING_ENABLED=True,
                   SUBSCRIPTION_REFUND_SDK_TEST_ENABLED=True,
                   TRANSBANK_INTEGRATION_TYPE=IntegrationType.TEST)
class RefundGatewayTests(SimpleTestCase):
    def test_01_processing_disabled(self):
        with self.settings(SUBSCRIPTION_REFUND_PROCESSING_ENABLED=False), patch(FACTORY) as factory:
            with self.assertRaises(ValidationError):
                process_webpay_test_refund(resolution_id=1, actor_id=1)
            factory.assert_not_called()

    def test_02_sdk_disabled(self):
        with self.settings(SUBSCRIPTION_REFUND_SDK_TEST_ENABLED=False), patch(FACTORY) as factory:
            with self.assertRaises(ValidationError):
                reconcile_webpay_test_refund(resolution_id=1, actor_id=1)
            factory.assert_not_called()

    def test_03_live_denied(self):
        with self.settings(TRANSBANK_INTEGRATION_TYPE=IntegrationType.LIVE), patch(FACTORY) as factory:
            with self.assertRaises(ValidationError):
                process_webpay_test_refund(resolution_id=1, actor_id=1)
            with self.assertRaises(ValidationError):
                reconcile_webpay_test_refund(resolution_id=1, actor_id=1)
            factory.assert_not_called()

    def test_04_lazy_factory(self):
        with patch(FACTORY) as factory:
            TestWebpayRefundGateway()
            factory.assert_not_called()

    def test_05_sdk_calls_exactly(self):
        with patch(FACTORY) as factory:
            gateway = TestWebpayRefundGateway()
            client = factory.return_value
            self.assertIs(gateway.status("fake"), client.status.return_value)
            self.assertIs(gateway.refund("fake", 15000), client.refund.return_value)
            factory.assert_called_once_with()
            client.status.assert_called_once_with("fake")
            client.refund.assert_called_once_with("fake", 15000)
            client.commit.assert_not_called()

    def test_06_invalid_input_no_sdk(self):
        with patch(FACTORY) as factory:
            gateway = TestWebpayRefundGateway()
            for token in (None, "", " ", 123):
                with self.assertRaises(ValidationError):
                    gateway.status(token)
                with self.assertRaises(ValidationError):
                    gateway.refund(token, 1)
            for amount in (True, 0, -1, 1.5, "15000", None):
                with self.assertRaises(ValidationError):
                    gateway.refund("fake", amount)
            factory.assert_not_called()

    def test_07_mode_rechecked(self):
        with patch(FACTORY) as factory:
            gateway = TestWebpayRefundGateway()
            gateway.status("fake")
            with self.settings(TRANSBANK_INTEGRATION_TYPE=IntegrationType.LIVE):
                with self.assertRaises(ValidationError):
                    gateway.refund("fake", 15000)
            factory.return_value.refund.assert_not_called()

    def test_08_delegates_reconciliation_only(self):
        with patch(FACTORY) as factory, patch("app.subscription_refund_gateway.reconcile_refund") as service:
            self.assertIs(reconcile_webpay_test_refund(resolution_id=7, actor_id=9), service.return_value)
            service.assert_called_once()
            self.assertEqual(service.call_args.kwargs["resolution_id"], 7)
            self.assertEqual(service.call_args.kwargs["actor_id"], 9)
            factory.assert_not_called()


@override_settings(SUBSCRIPTION_PENALTY_POLICY=fixtures.POLICY,
                   SUBSCRIPTION_REFUND_PROCESSING_ENABLED=True,
                   SUBSCRIPTION_REFUND_SDK_TEST_ENABLED=True,
                   TRANSBANK_INTEGRATION_TYPE=IntegrationType.TEST)
class RefundGatewayIntegrationTests(TransactionTestCase):
    # Reuse the existing fixture helpers, not the inherited test methods.
    setUp = fixtures.SubscriptionRefundTests.setUp
    make_report = fixtures.SubscriptionRefundTests.make_report
    register = fixtures.SubscriptionRefundTests.register
    prepare = fixtures.SubscriptionRefundTests.prepare
    state = fixtures.SubscriptionRefundTests.state

    def test_09_process_and_duplicate(self):
        self.prepare()
        with patch(FACTORY, return_value=self.gateway) as factory:
            self.assertEqual(process_webpay_test_refund(resolution_id=self.row.pk, actor_id=self.admin.pk), "CONFIRMED")
            self.assertEqual(process_webpay_test_refund(resolution_id=self.row.pk, actor_id=self.admin.pk), "CONFIRMED")
            factory.assert_called_once_with()
        self.gateway.refund.assert_called_once_with(self.payment.webpay_token, 15000)
        self.state("CONFIRMED")

    def test_10_timeout_reconcile_and_permissions(self):
        self.prepare()
        self.gateway.refund.side_effect = TimeoutError()
        with patch(FACTORY, return_value=self.gateway) as factory:
            with self.assertRaises(ValidationError):
                process_webpay_test_refund(resolution_id=self.row.pk, actor_id=self.artist.user_id)
            factory.assert_not_called()
            self.assertEqual(process_webpay_test_refund(resolution_id=self.row.pk, actor_id=self.admin.pk), "REVIEW_REQUIRED")
            self.gateway.status.side_effect = None
            self.gateway.status.return_value = self.after
            self.assertEqual(reconcile_webpay_test_refund(resolution_id=self.row.pk, actor_id=self.admin.pk), "CONFIRMED")
        self.gateway.refund.assert_called_once()
        self.gateway.commit.assert_not_called()
        self.state("CONFIRMED")
