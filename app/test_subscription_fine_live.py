from datetime import timedelta
from unittest.mock import patch
from django.core.exceptions import ValidationError
from django.test import TransactionTestCase, override_settings
from django.utils import timezone
from transbank.common.integration_type import IntegrationType
from . import test_subscription_breach_obligations as fixtures
from .models import SubscriptionFinePayment, WebpayTransaction
from .subscription_fine_checkout import start_live_fine_payment, start_test_fine_payment, LIVE_PAYMENT_URL, TEST_PAYMENT_URL
from .subscription_fine_confirmation import confirm_live_fine_payment, confirm_test_fine_payment
from .subscription_fine_recovery import reconcile_live_fine_payment, reconcile_test_fine_payment


@override_settings(SUBSCRIPTION_PENALTY_POLICY=fixtures.POLICY,
    SUBSCRIPTION_FINE_PROCESSING_ENABLED=True, SUBSCRIPTION_FINE_SDK_LIVE_ENABLED=True,
    SUBSCRIPTION_FINE_LIVE_APPROVED=True, SUBSCRIPTION_FINE_SDK_TEST_ENABLED=False,
    TRANSBANK_INTEGRATION_TYPE=IntegrationType.LIVE, TRANSBANK_COMMERCE_CODE="fine-live-fixture",
    TRANSBANK_API_KEY="fake-live-key-only", FRONTEND_URL="https://example.invalid")
class FineLiveTests(TransactionTestCase):
    make_report = fixtures.SubscriptionBreachObligationTests.make_report
    register = fixtures.SubscriptionBreachObligationTests.register

    def setUp(self):
        fixtures.SubscriptionBreachObligationTests.setUp(self)
        self.resolution, _ = self.register()
        for name in ("checkout", "confirmation", "recovery"):
            patcher = patch("app.subscription_fine_" + name + "._new_transaction")
            factory = patcher.start()
            self.addCleanup(patcher.stop)
            setattr(self, name, factory)
        self.checkout.return_value.create.return_value = {"url": LIVE_PAYMENT_URL, "token": "fake-live-token"}

    def start(self):
        return start_live_fine_payment(resolution_id=self.resolution.pk, payer_id=self.producer.user_id)

    def started(self):
        result = self.start()
        self.assertEqual(result.status, "PENDING")
        attempt = SubscriptionFinePayment.objects.get(pk=result.attempt_id)
        self.response = dict(buy_order=attempt.buy_order, session_id=attempt.session_id,
            amount=1000, status="AUTHORIZED", response_code=0, authorization_code="ABC123")
        return attempt

    def confirm(self, attempt):
        return confirm_live_fine_payment(attempt_id=attempt.pk, payer_id=self.producer.user_id, token=attempt.webpay_token)

    def recover(self, attempt):
        return reconcile_live_fine_payment(attempt_id=attempt.pk, payer_id=self.producer.user_id)

    def denied(self):
        with self.assertRaises(ValidationError):
            self.start()
        self.checkout.assert_not_called()
        self.assertFalse(SubscriptionFinePayment.objects.exists())

    def test_all_live_flags_required(self):
        for flag in ("SUBSCRIPTION_FINE_PROCESSING_ENABLED", "SUBSCRIPTION_FINE_SDK_LIVE_ENABLED", "SUBSCRIPTION_FINE_LIVE_APPROVED"):
            with self.subTest(flag=flag), self.settings(**{flag:False}):
                self.denied()

    def test_wrong_merchant(self):
        with self.settings(TRANSBANK_COMMERCE_CODE="another-merchant"):
            self.denied()

    def test_missing_credentials(self):
        with self.settings(TRANSBANK_API_KEY=""):
            self.denied()

    def test_http_return_denied(self):
        with self.settings(FRONTEND_URL="http://localhost:3000"):
            self.denied()

    def test_live_disabled_in_test(self):
        with self.settings(TRANSBANK_INTEGRATION_TYPE=IntegrationType.TEST, SUBSCRIPTION_FINE_SDK_TEST_ENABLED=True):
            self.denied()

    def test_test_entry_points_do_not_operate_live(self):
        with self.settings(SUBSCRIPTION_FINE_SDK_TEST_ENABLED=True):
            with self.assertRaises(ValidationError):
                start_test_fine_payment(resolution_id=self.resolution.pk, payer_id=self.producer.user_id,
                    return_url="https://example.invalid/api/subscription-fine-payments/return/")
            self.checkout.assert_not_called()
            attempt = self.started()
            with self.assertRaises(ValidationError):
                confirm_test_fine_payment(attempt_id=attempt.pk, payer_id=self.producer.user_id, token=attempt.webpay_token)
            with self.assertRaises(ValidationError):
                reconcile_test_fine_payment(attempt_id=attempt.pk, payer_id=self.producer.user_id)
            self.confirmation.assert_not_called()
            self.recovery.assert_not_called()

    def test_live_create_and_confirm_once(self):
        attempt = self.started()
        self.assertEqual(attempt.payment_environment, "LIVE")
        self.assertEqual(self.start().token, "")
        self.checkout.return_value.create.assert_called_once_with(attempt.buy_order, attempt.session_id, 1000,
            "https://example.invalid/api/subscription-fine-payments/return/")
        self.confirmation.return_value.commit.return_value = self.response
        self.assertEqual(self.confirm(attempt), "AUTHORIZED")
        self.assertEqual(self.confirm(attempt), "AUTHORIZED")
        self.confirmation.return_value.commit.assert_called_once_with(attempt.webpay_token)
        self.resolution.refresh_from_db()
        self.assertEqual(self.resolution.fine_status, "CONFIRMED")
        self.assertEqual(self.resolution.refund_status, "PENDING")
        self.assertEqual(WebpayTransaction.objects.count(), 1)

    def test_live_explicit_https_port(self):
        self.checkout.return_value.create.return_value["url"] = LIVE_PAYMENT_URL.replace(".cl/", ".cl:443/")
        result = self.start()
        self.assertEqual((result.status, result.url), ("PENDING", LIVE_PAYMENT_URL))

    def test_test_url_rejected_live(self):
        self.checkout.return_value.create.return_value["url"] = TEST_PAYMENT_URL
        self.assertEqual(self.start().status, "REVIEW_REQUIRED")
        self.assertEqual(self.start().token, "")
        self.checkout.return_value.create.assert_called_once()

    def test_live_timeout_status_only(self):
        attempt = self.started()
        self.confirmation.return_value.commit.side_effect = TimeoutError()
        self.assertEqual(self.confirm(attempt), "REVIEW_REQUIRED")
        self.assertEqual(self.confirm(attempt), "REVIEW_REQUIRED")
        self.confirmation.return_value.commit.assert_called_once()
        SubscriptionFinePayment.objects.filter(pk=attempt.pk).update(updated_at=timezone.now()-timedelta(minutes=16))
        self.recovery.return_value.status.return_value = self.response
        self.assertEqual(self.recover(attempt), "AUTHORIZED")
        self.recovery.return_value.status.assert_called_once_with(attempt.webpay_token)
        self.recovery.return_value.commit.assert_not_called()

    def test_live_confirm_and_recover_flags(self):
        attempt = self.started()
        with self.settings(SUBSCRIPTION_FINE_LIVE_APPROVED=False):
            with self.assertRaises(ValidationError):
                self.confirm(attempt)
            with self.assertRaises(ValidationError):
                self.recover(attempt)
        self.confirmation.assert_not_called()
        self.recovery.assert_not_called()
