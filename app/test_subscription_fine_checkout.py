from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.db import connection, transaction
from django.test import TransactionTestCase, override_settings
from transbank.common.integration_type import IntegrationType

from .models import SubscriptionFinePayment, WebpayTransaction, SubscriptionBreachResolution
from . import test_subscription_breach_obligations as fixtures
from .subscription_fine_checkout import start_test_fine_payment, TEST_PAYMENT_URL

FACTORY = "app.subscription_fine_checkout._new_transaction"
RETURN = "http://127.0.0.1:8000/api/subscription-fine-payments/return/"


@override_settings(
    SUBSCRIPTION_PENALTY_POLICY=fixtures.POLICY,
    SUBSCRIPTION_FINE_PROCESSING_ENABLED=True,
    SUBSCRIPTION_FINE_SDK_TEST_ENABLED=True,
    TRANSBANK_INTEGRATION_TYPE=IntegrationType.TEST,
    TRANSBANK_COMMERCE_CODE="fine-start-test",
    TRANSBANK_API_KEY="fake-key",
)
class FineCheckoutTests(TransactionTestCase):
    make_report = fixtures.SubscriptionBreachObligationTests.make_report
    register = fixtures.SubscriptionBreachObligationTests.register

    def setUp(self):
        fixtures.SubscriptionBreachObligationTests.setUp(self)
        self.resolution, _ = self.register()
        patcher = patch(FACTORY)
        self.mock = patcher.start()
        self.addCleanup(patcher.stop)
        self.gateway = self.mock.return_value
        self.gateway.create.return_value = {"url": TEST_PAYMENT_URL, "token": "fine-fake-token"}

    def start(self, **kwargs):
        return start_test_fine_payment(**{
            "resolution_id": self.resolution.pk,
            "payer_id": self.producer.user_id,
            "return_url": RETURN,
            **kwargs,
        })

    def denied(self, **kwargs):
        with self.assertRaises(ValidationError):
            self.start(**kwargs)
        self.mock.assert_not_called()
        self.assertFalse(SubscriptionFinePayment.objects.exists())

    def test_start_durable_claim_before_network(self):
        def provider(order, session, amount, url):
            self.assertFalse(connection.in_atomic_block)
            self.assertTrue(connection.get_autocommit())
            row = SubscriptionFinePayment.objects.get(buy_order=order)
            self.assertEqual(row.status, "STARTING")
            self.assertEqual((session, amount, url), (row.session_id, 1000, RETURN))
            return {"url": TEST_PAYMENT_URL, "token": "fine-fake-token"}
        self.gateway.create.side_effect = provider
        result = self.start()
        self.assertEqual((result.status, result.url, result.token), ("PENDING", TEST_PAYMENT_URL, "fine-fake-token"))
        self.assertNotIn("fine-fake-token", repr(result))
        self.resolution.refresh_from_db()
        self.assertEqual(self.resolution.fine_status, "PENDING")
        self.assertEqual(self.resolution.refund_status, "PENDING")
        self.assertEqual(WebpayTransaction.objects.count(), 1)
        self.gateway.commit.assert_not_called()
        self.gateway.refund.assert_not_called()

    def test_duplicate_no_second_create_or_token_disclosure(self):
        first = self.start()
        second = self.start()
        self.assertEqual(first.attempt_id, second.attempt_id)
        self.assertEqual((second.url, second.token), ("", ""))
        self.gateway.create.assert_called_once()

    def test_timeout_blocks_retry(self):
        self.gateway.create.side_effect = TimeoutError("secret-provider-details")
        first = self.start()
        self.assertEqual(first.status, "REVIEW_REQUIRED")
        self.assertEqual(self.start().attempt_id, first.attempt_id)
        self.resolution.refresh_from_db()
        self.assertEqual(self.resolution.fine_status, "REVIEW_REQUIRED")
        self.gateway.create.assert_called_once()

    def test_invalid_response_blocks_retry(self):
        self.gateway.create.return_value = {"url": "https://example.invalid/pay", "token": "fake"}
        self.assertEqual(self.start().status, "REVIEW_REQUIRED")
        self.assertEqual(self.start().status, "REVIEW_REQUIRED")
        self.gateway.create.assert_called_once()

    def test_invalid_token_blocks_retry(self):
        self.gateway.create.return_value = {"url": TEST_PAYMENT_URL, "token": "invalid token"}
        self.assertEqual(self.start().status, "REVIEW_REQUIRED")
        self.assertIsNone(SubscriptionFinePayment.objects.get().webpay_token)

    def test_artist_denied(self):
        self.denied(payer_id=self.artist.user_id)

    def test_admin_denied(self):
        self.denied(payer_id=self.admin.pk)

    def test_unknown_resolution_denied(self):
        self.denied(resolution_id=self.resolution.pk + 100000)

    def test_closed_producer_denied(self):
        from django.utils import timezone
        self.producer.cuenta_cerrada_en = timezone.now()
        self.producer.save(update_fields=["cuenta_cerrada_en"])
        self.denied()

    def test_wrong_merchant_denied(self):
        with self.settings(TRANSBANK_COMMERCE_CODE="other-merchant"):
            self.denied()

    def test_live_denied(self):
        with self.settings(TRANSBANK_INTEGRATION_TYPE=IntegrationType.LIVE):
            self.denied()

    def test_processing_disabled(self):
        with self.settings(SUBSCRIPTION_FINE_PROCESSING_ENABLED=False):
            self.denied()

    def test_sdk_disabled(self):
        with self.settings(SUBSCRIPTION_FINE_SDK_TEST_ENABLED=False):
            self.denied()

    def test_changed_amount_denied(self):
        SubscriptionBreachResolution.objects.filter(pk=self.resolution.pk).update(fine_amount_clp=1)
        self.denied()

    def test_invalid_return_url_denied(self):
        for url in ("https://example.invalid/other", "http://example.invalid" + RETURN.split(":8000")[1], RETURN + "?next=x"):
            with self.subTest(url=url):
                self.denied(return_url=url)

    def test_atomic_caller_denied(self):
        with transaction.atomic():
            self.denied()
