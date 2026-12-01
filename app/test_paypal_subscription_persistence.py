"""Prepared subscription persistence with synthetic LIVE evidence only."""
from datetime import timedelta
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.utils import timezone
from . import test_paypal_subscription_contract as fixtures
from .models import PaymentAttempt, PaymentOrder, SubscriptionPaymentContract, WebpayTransaction
from .payment_orders import PaymentOrderError
from .paypal_subscription_persistence import persist_paypal_subscription_contract
from .subscription_membership import has_active_subscription


@override_settings(PAYPAL_COMMERCIAL_FULFILLMENT_ENABLED=True)
class PayPalSubscriptionPersistenceTests(TestCase):
    subscription = fixtures.PayPalSubscriptionContractTests.subscription
    capture = fixtures.PayPalSubscriptionContractTests.capture
    assert_no_delivery = fixtures.PayPalSubscriptionContractTests.assert_no_delivery

    def setUp(self):
        fixtures.PayPalSubscriptionContractTests.setUp(self)

    def persist(self, attempt, buyer=None):
        return persist_paypal_subscription_contract(
            buyer_id=(buyer or self.buyer).pk, attempt_id=attempt.public_id,
        )

    def test_persists_once_without_activation(self):
        attempt = self.capture()
        first = self.persist(attempt)
        second = self.persist(attempt)
        self.assertEqual(first, second)
        self.assertEqual(SubscriptionPaymentContract.objects.count(), 1)
        row = SubscriptionPaymentContract.objects.get(order=self.order)
        self.assertEqual(row.attempt_id, attempt.pk)
        self.assertEqual(first["contract"], self.order.subscription_snapshot)
        self.assertFalse(first["fulfilled"])
        self.assertFalse(has_active_subscription(self.buyer.pk, self.plan.pk))
        self.assertFalse(WebpayTransaction.objects.exists())
        self.assert_no_delivery()

    @override_settings(PAYPAL_COMMERCIAL_FULFILLMENT_ENABLED=False)
    def test_disabled_rejected(self):
        with self.assertRaises(PaymentOrderError):
            self.persist(self.capture())
        self.assertFalse(SubscriptionPaymentContract.objects.exists())

    def test_other_buyer_rejected(self):
        with self.assertRaises(PaymentOrderError):
            self.persist(self.capture(), self.other)
        self.assertFalse(SubscriptionPaymentContract.objects.exists())

    def test_database_rejects_sandbox(self):
        attempt = self.capture(environment="TEST")
        with self.assertRaises(IntegrityError), transaction.atomic():
            SubscriptionPaymentContract.objects.create(order=self.order, attempt=attempt, prepared_at=timezone.now())
        self.assertFalse(SubscriptionPaymentContract.objects.exists())

    def test_database_rejects_missing_rate(self):
        attempt = self.capture(rate=None)
        with self.assertRaises(IntegrityError), transaction.atomic():
            SubscriptionPaymentContract.objects.create(order=self.order, attempt=attempt, prepared_at=timezone.now())
        self.assertFalse(SubscriptionPaymentContract.objects.exists())

    def test_database_rejects_foreign_order(self):
        attempt = self.capture()
        foreign = PaymentOrder.objects.create(
            buyer=self.other, kind="SUBSCRIPTION", subscription=self.plan,
            amount_clp=self.order.amount_clp, currency="CLP",
            subscription_snapshot=self.order.subscription_snapshot, status="REVIEW_REQUIRED",
        )
        with self.assertRaises(IntegrityError), transaction.atomic():
            SubscriptionPaymentContract.objects.create(order=foreign, attempt=attempt, prepared_at=timezone.now())
        self.assertFalse(SubscriptionPaymentContract.objects.exists())

    def test_database_rejects_invalid_dates(self):
        attempt = self.capture()
        for timestamp in (self.order.created_at - timedelta(days=1), timezone.now() + timedelta(days=1)):
            with self.subTest(timestamp=timestamp):
                with self.assertRaises(IntegrityError), transaction.atomic():
                    SubscriptionPaymentContract.objects.create(order=self.order, attempt=attempt, prepared_at=timestamp)
        self.assertFalse(SubscriptionPaymentContract.objects.exists())

    def test_prepared_contract_is_immutable(self):
        attempt = self.capture()
        self.persist(attempt)
        row = SubscriptionPaymentContract.objects.get(order=self.order)
        with self.assertRaises(IntegrityError), transaction.atomic():
            SubscriptionPaymentContract.objects.filter(pk=row.pk).update(prepared_at=timezone.now() + timedelta(seconds=1))
        with self.assertRaises(IntegrityError), transaction.atomic():
            SubscriptionPaymentContract.objects.filter(pk=row.pk).delete()
        self.assertTrue(SubscriptionPaymentContract.objects.filter(pk=row.pk).exists())
        self.assert_no_delivery()
