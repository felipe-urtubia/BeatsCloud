from datetime import timedelta
from unittest.mock import patch

from django.core.exceptions import ImproperlyConfigured, ValidationError
from django.test import SimpleTestCase, TransactionTestCase, override_settings
from transbank.common.integration_type import IntegrationType
from beatcloud.commercial_config import load_commercial_flag
from . import test_subscription_refunds as fixtures
from .subscription_refund_gateway import (
    LiveWebpayRefundGateway, process_webpay_live_refund,
    reconcile_webpay_live_refund, process_webpay_test_refund,
)

FACTORY = "app.subscription_refund_gateway._new_transaction"


class RefundLiveFlagTests(SimpleTestCase):
    def test_flag_defaults_and_validation(self):
        self.assertFalse(load_commercial_flag({}, "FLAG"))
        self.assertTrue(load_commercial_flag({"FLAG": "true"}, "FLAG"))
        self.assertFalse(load_commercial_flag({"FLAG": "false"}, "FLAG"))
        with self.assertRaises(ImproperlyConfigured):
            load_commercial_flag({"FLAG": "1"}, "FLAG")


@override_settings(
    SUBSCRIPTION_PENALTY_POLICY=fixtures.POLICY,
    SUBSCRIPTION_REFUND_PROCESSING_ENABLED=True,
    SUBSCRIPTION_REFUND_SDK_LIVE_ENABLED=True,
    SUBSCRIPTION_REFUND_LIVE_APPROVED=True,
    TRANSBANK_INTEGRATION_TYPE=IntegrationType.LIVE,
    TRANSBANK_COMMERCE_CODE="live-refund-fixture",
    TRANSBANK_API_KEY="fake-live-key-only",
)
class RefundLiveTests(TransactionTestCase):
    make_report = fixtures.SubscriptionRefundTests.make_report
    register = fixtures.SubscriptionRefundTests.register
    prepare = fixtures.SubscriptionRefundTests.prepare
    state = fixtures.SubscriptionRefundTests.state
    run_refund = fixtures.SubscriptionRefundTests.run_refund

    def setUp(self):
        fixtures.SubscriptionRefundTests.setUp(self)
        self.prepare()
        self.assertEqual(self.payment.payment_environment, "LIVE")

    def process(self, actor=None):
        return process_webpay_live_refund(resolution_id=self.row.pk, actor_id=(actor or self.admin).pk)

    def reconcile(self):
        return reconcile_webpay_live_refund(resolution_id=self.row.pk, actor_id=self.admin.pk)

    def test_each_flag_required(self):
        for flag in ("SUBSCRIPTION_REFUND_PROCESSING_ENABLED", "SUBSCRIPTION_REFUND_SDK_LIVE_ENABLED", "SUBSCRIPTION_REFUND_LIVE_APPROVED"):
            with self.subTest(flag=flag), self.settings(**{flag: False}), patch(FACTORY) as factory:
                with self.assertRaises(ValidationError):
                    self.process()
                factory.assert_not_called()
        self.state("PENDING")

    def test_wrong_environment_denied(self):
        with self.settings(TRANSBANK_INTEGRATION_TYPE=IntegrationType.TEST), patch(FACTORY) as factory:
            with self.assertRaises(ValidationError):
                self.process()
            factory.assert_not_called()
        self.state("PENDING")

    def test_wrong_merchant_denied(self):
        with self.settings(TRANSBANK_COMMERCE_CODE="another-merchant"), patch(FACTORY) as factory:
            with self.assertRaises(ValidationError):
                self.process()
            factory.assert_not_called()
        self.state("PENDING")

    def test_missing_credentials_denied(self):
        with self.settings(TRANSBANK_API_KEY=""), patch(FACTORY) as factory:
            with self.assertRaises(ValidationError):
                self.process()
            factory.assert_not_called()
        self.state("PENDING")

    def test_default_core_cannot_operate_live(self):
        with self.assertRaises(ValidationError):
            self.run_refund()
        self.assertEqual(self.gateway.mock_calls, [])
        self.state("PENDING")

    def test_test_adapter_cannot_operate_live(self):
        with self.settings(SUBSCRIPTION_REFUND_SDK_TEST_ENABLED=True), patch(FACTORY) as factory:
            with self.assertRaises(ValidationError):
                process_webpay_test_refund(resolution_id=self.row.pk, actor_id=self.admin.pk)
            factory.assert_not_called()
        self.state("PENDING")

    def test_live_simulated_success_and_no_duplicate(self):
        with patch(FACTORY, return_value=self.gateway) as factory:
            self.assertEqual(self.process(), "CONFIRMED")
            self.assertEqual(self.process(), "CONFIRMED")
            factory.assert_called_once_with()
        self.gateway.refund.assert_called_once_with(self.payment.webpay_token, 15000)
        self.gateway.commit.assert_not_called()
        self.state("CONFIRMED")

    def test_non_admin_denied(self):
        with patch(FACTORY) as factory:
            with self.assertRaises(ValidationError):
                self.process(actor=self.producer.user)
            factory.assert_not_called()
        self.state("PENDING")

    def test_timeout_status_only_reconciliation(self):
        self.gateway.refund.side_effect = TimeoutError()
        with patch(FACTORY, return_value=self.gateway):
            self.assertEqual(self.process(), "REVIEW_REQUIRED")
            self.gateway.status.side_effect = None
            self.gateway.status.return_value = self.after
            self.assertEqual(self.reconcile(), "CONFIRMED")
        self.gateway.refund.assert_called_once()
        self.gateway.commit.assert_not_called()
        self.state("CONFIRMED")

    def test_expired_payment_no_provider(self):
        with patch("app.subscription_refunds.timezone.now", return_value=self.payment.timestamp + timedelta(days=8)), patch(FACTORY) as factory:
            with self.assertRaises(ValidationError):
                self.process()
            factory.assert_not_called()
        self.state("PENDING")

    def test_expired_review_no_provider(self):
        self.gateway.refund.side_effect = TimeoutError()
        with patch(FACTORY, return_value=self.gateway):
            self.assertEqual(self.process(), "REVIEW_REQUIRED")
        with patch("app.subscription_refunds.timezone.now", return_value=self.payment.timestamp + timedelta(days=8)), patch(FACTORY) as factory:
            with self.assertRaises(ValidationError):
                self.reconcile()
            factory.assert_not_called()
        self.state("REVIEW_REQUIRED")

    def test_pinned_gateway_blocks_merchant_switch(self):
        with patch(FACTORY) as factory:
            gateway = LiveWebpayRefundGateway()
            gateway.status("fake-token")
            with self.settings(TRANSBANK_COMMERCE_CODE="another-merchant"):
                with self.assertRaises(ValidationError):
                    gateway.refund("fake-token", 15000)
            factory.return_value.refund.assert_not_called()
            factory.assert_called_once_with()
