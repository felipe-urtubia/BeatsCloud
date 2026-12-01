from unittest.mock import Mock
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction, connection
from django.test import TransactionTestCase, override_settings
from . import test_paypal_subscription_fine_persistence as fixtures
from .models import PayPalSubscriptionFineOrder, PaymentAttempt, SubscriptionFinePayment
from .paypal_subscription_fine_order import create_paypal_subscription_fine_order, _claim


@override_settings(PAYPAL_SANDBOX_ENABLED=False, PAYPAL_COMMERCIAL_FULFILLMENT_ENABLED=True,
                   PAYPAL_SUBSCRIPTION_ACTIVATION_ENABLED=True, PAYPAL_SUBSCRIPTION_FINE_RESERVATION_ENABLED=True,
                   PAYPAL_SUBSCRIPTION_FINE_QUOTE_ENABLED=True, PAYPAL_SUBSCRIPTION_FINE_CLP_PER_USD="1000",
                   PAYPAL_SUBSCRIPTION_FINE_ORDER_ENABLED=True)
class PayPalSubscriptionFineOrderTests(TransactionTestCase):
    subscription = fixtures.PayPalSubscriptionFinePersistenceTests.subscription
    capture = fixtures.PayPalSubscriptionFinePersistenceTests.capture
    activate = fixtures.PayPalSubscriptionFinePersistenceTests.activate
    post_report = fixtures.PayPalSubscriptionFinePersistenceTests.post_report
    create_report = fixtures.PayPalSubscriptionFinePersistenceTests.create_report
    raw_report = fixtures.PayPalSubscriptionFinePersistenceTests.raw_report
    policy_order = fixtures.PayPalSubscriptionFinePersistenceTests.policy_order
    resolved = fixtures.PayPalSubscriptionFinePersistenceTests.resolved
    valid = fixtures.PayPalSubscriptionFinePersistenceTests.valid
    register = fixtures.PayPalSubscriptionFinePersistenceTests.register
    reserve = fixtures.PayPalSubscriptionFinePersistenceTests.reserve
    quote = fixtures.PayPalSubscriptionFinePersistenceTests.quote
    verify = fixtures.PayPalSubscriptionFinePersistenceTests.verify
    persist = fixtures.PayPalSubscriptionFinePersistenceTests.persist

    def setUp(self):
        fixtures.PayPalSubscriptionFinePersistenceTests.setUp(self)
        self.intent, _ = self.persist()
        self.gateway = Mock()
        self.gateway.create.side_effect = self.evidence

    def evidence(self, **terms):
        self.assertFalse(connection.in_atomic_block)
        self.assertEqual(PayPalSubscriptionFineOrder.objects.get().status, "STARTING")
        self.assertEqual(terms["amount_minor"], 500)
        self.assertEqual(terms["request_id"], "fine-" + self.reservation.request_id.hex)
        return dict(terms, status="CREATED", provider_reference="FINEORDER90")

    def create(self, **changes):
        args = dict(intent_id=self.intent.pk, payer_id=self.payer_id, gateway=self.gateway)
        args.update(changes)
        return create_paypal_subscription_fine_order(**args)

    def test_creation_once_no_capture(self):
        count = PaymentAttempt.objects.count()
        row = self.create()
        self.assertEqual(row.status, "PENDING")
        self.assertEqual(row.provider_reference, "FINEORDER90")
        self.assertEqual(self.create().pk, row.pk)
        self.gateway.create.assert_called_once()
        self.assertEqual(PaymentAttempt.objects.count(), count)
        self.assertFalse(SubscriptionFinePayment.objects.exists())

    def test_disabled(self):
        with override_settings(PAYPAL_SUBSCRIPTION_FINE_ORDER_ENABLED=False), self.assertRaises(ValidationError):
            self.create()
        self.gateway.create.assert_not_called()
        self.assertFalse(PayPalSubscriptionFineOrder.objects.exists())

    def test_other_payer_and_inactive(self):
        with self.assertRaises(ValidationError):
            self.create(payer_id=self.buyer.pk)
        from django.contrib.auth import get_user_model
        get_user_model().objects.filter(pk=self.payer_id).update(is_active=False)
        with self.assertRaises(ValidationError):
            self.create()
        self.gateway.create.assert_not_called()

    def test_timeout_never_recreates(self):
        self.gateway.create.side_effect = TimeoutError()
        self.assertEqual(self.create().status, "REVIEW_REQUIRED")
        self.assertEqual(self.create().status, "REVIEW_REQUIRED")
        self.gateway.create.assert_called_once()

    def test_crash_after_claim_no_retry(self):
        row, terms = _claim(self.intent.pk, self.payer_id)
        self.assertIsNotNone(terms)
        self.assertEqual(self.create().status, "STARTING")
        self.gateway.create.assert_not_called()

    def test_mismatched_amount_no_pending(self):
        self.gateway.create.side_effect = lambda **terms: dict(self.evidence(**terms), amount_minor=1)
        self.assertEqual(self.create().status, "REVIEW_REQUIRED")
        self.assertIsNone(PayPalSubscriptionFineOrder.objects.get().provider_reference)

    def test_independent_transaction_required(self):
        with transaction.atomic(), self.assertRaises(ValidationError):
            self.create()
        self.gateway.create.assert_not_called()

    def test_database_rejects_direct_pending_and_mutation(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            PayPalSubscriptionFineOrder.objects.create(intent=self.intent, status="PENDING", provider_reference="FAKE")
        row = self.create()
        with self.assertRaises(IntegrityError), transaction.atomic():
            PayPalSubscriptionFineOrder.objects.filter(pk=row.pk).update(provider_reference="OTHER")
        with self.assertRaises(IntegrityError), transaction.atomic():
            PayPalSubscriptionFineOrder.objects.filter(pk=row.pk).delete()
        with self.assertRaises(IntegrityError), transaction.atomic():
            PayPalSubscriptionFineOrder.objects.create(intent=self.intent)
