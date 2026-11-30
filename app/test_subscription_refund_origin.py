from unittest.mock import patch
from datetime import timedelta

from django.core.exceptions import ValidationError
from django.test import TransactionTestCase, override_settings
from django.utils import timezone
from transbank.common.integration_type import IntegrationType

from . import test_subscription_refunds as fixtures
from .models import SubscriptionBreachResolution
from .subscription_refund_gateway import process_webpay_test_refund


@override_settings(
    SUBSCRIPTION_PENALTY_POLICY=fixtures.POLICY,
    SUBSCRIPTION_REFUND_PROCESSING_ENABLED=True,
    SUBSCRIPTION_REFUND_SDK_TEST_ENABLED=True,
    TRANSBANK_INTEGRATION_TYPE=IntegrationType.TEST,
    TRANSBANK_COMMERCE_CODE="refund-origin-fixture",
    TRANSBANK_API_KEY="fake-key-only",
)
class RefundOriginTests(TransactionTestCase):
    make_report = fixtures.SubscriptionRefundTests.make_report
    register = fixtures.SubscriptionRefundTests.register
    prepare = fixtures.SubscriptionRefundTests.prepare
    run_refund = fixtures.SubscriptionRefundTests.run_refund
    reconcile = fixtures.SubscriptionRefundTests.reconcile
    state = fixtures.SubscriptionRefundTests.state

    def setUp(self):
        fixtures.SubscriptionRefundTests.setUp(self)
        self.prepare()

    def test_matching_origin(self):
        self.assertEqual(self.run_refund(), "CONFIRMED")
        self.state("CONFIRMED")

    def test_other_merchant_no_provider(self):
        with self.settings(TRANSBANK_COMMERCE_CODE="other-merchant"):
            with self.assertRaises(ValidationError):
                self.run_refund()
        self.assertEqual(self.gateway.mock_calls, [])
        self.state("PENDING")

    def test_live_config_no_provider(self):
        with self.settings(TRANSBANK_INTEGRATION_TYPE=IntegrationType.LIVE):
            with self.assertRaises(ValidationError):
                self.run_refund()
        self.assertEqual(self.gateway.mock_calls, [])
        self.state("PENDING")

    def test_wrong_merchant_sdk_not_constructed(self):
        with self.settings(TRANSBANK_COMMERCE_CODE="other-merchant"), patch(
            "app.subscription_refund_gateway._new_transaction"
        ) as factory:
            with self.assertRaises(ValidationError):
                process_webpay_test_refund(resolution_id=self.row.pk, actor_id=self.admin.pk)
            factory.assert_not_called()
        self.state("PENDING")

    def test_origin_checked_again_before_refund(self):
        with patch("app.subscription_refunds.allows_payment_operation", side_effect=[True, True, False, True]):
            self.assertEqual(self.run_refund(), "REVIEW_REQUIRED")
        self.gateway.status.assert_called_once()
        self.gateway.refund.assert_not_called()
        self.state("REVIEW_REQUIRED")

    def test_reconcile_wrong_merchant_no_provider(self):
        self.gateway.refund.side_effect = TimeoutError()
        self.assertEqual(self.run_refund(), "REVIEW_REQUIRED")
        self.gateway.reset_mock()
        with self.settings(TRANSBANK_COMMERCE_CODE="other-merchant"):
            with self.assertRaises(ValidationError):
                self.reconcile()
        self.assertEqual(self.gateway.mock_calls, [])
        self.state("REVIEW_REQUIRED")

    def test_key_rotation_same_merchant(self):
        with self.settings(TRANSBANK_API_KEY="rotated-fake-key"):
            self.assertEqual(self.run_refund(), "CONFIRMED")
        self.state("CONFIRMED")

    def test_finish_rejects_changed_configuration(self):
        with patch("app.subscription_refunds.allows_payment_operation", side_effect=[True, True, True, True, False]):
            self.assertEqual(self.run_refund(), "REVIEW_REQUIRED")
        self.gateway.refund.assert_called_once()
        self.state("REVIEW_REQUIRED")


@override_settings(
    SUBSCRIPTION_PENALTY_POLICY=fixtures.POLICY,
    SUBSCRIPTION_REFUND_PROCESSING_ENABLED=True,
    TRANSBANK_INTEGRATION_TYPE=IntegrationType.TEST,
    TRANSBANK_COMMERCE_CODE="",
    TRANSBANK_API_KEY="",
)
class UnknownRefundOriginTests(TransactionTestCase):
    make_report = fixtures.SubscriptionRefundTests.make_report
    register = fixtures.SubscriptionRefundTests.register
    prepare = fixtures.SubscriptionRefundTests.prepare
    run_refund = fixtures.SubscriptionRefundTests.run_refund
    state = fixtures.SubscriptionRefundTests.state

    def test_unknown_original_payment_is_never_refunded(self):
        fixtures.SubscriptionRefundTests.setUp(self)
        self.prepare()
        self.assertEqual(self.payment.payment_environment, "UNKNOWN")
        with self.settings(TRANSBANK_COMMERCE_CODE="refund-fixture", TRANSBANK_API_KEY="fake-key"):
            with self.assertRaises(ValidationError):
                self.run_refund()
        self.assertEqual(self.gateway.mock_calls, [])
        self.state("PENDING")
