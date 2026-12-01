"""Subscription activation with synthetic LIVE captures, never network payments."""
from datetime import timedelta
from unittest.mock import patch
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.utils import timezone
from . import test_paypal_subscription_contract as fixtures
from .models import PaymentOrder, SubscriptionPaymentContract, WebpayTransaction
from .payment_orders import PaymentOrderError
from .paypal_subscription_activation import activate_paypal_subscription
from .paypal_subscription_persistence import persist_paypal_subscription_contract
from .subscription_membership import has_active_subscription, active_subscription_ids, subscription_periods, calculate_subscription_expiry


@override_settings(PAYPAL_COMMERCIAL_FULFILLMENT_ENABLED=True, PAYPAL_SUBSCRIPTION_ACTIVATION_ENABLED=True)
class PayPalSubscriptionActivationTests(TestCase):
    subscription = fixtures.PayPalSubscriptionContractTests.subscription
    capture = fixtures.PayPalSubscriptionContractTests.capture
    assert_no_delivery = fixtures.PayPalSubscriptionContractTests.assert_no_delivery

    def setUp(self):
        fixtures.PayPalSubscriptionContractTests.setUp(self)

    def activate(self, attempt, buyer=None):
        return activate_paypal_subscription(buyer_id=(buyer or self.buyer).pk, attempt_id=attempt.public_id)

    def test_activation_grants_membership_once(self):
        attempt = self.capture()
        first = self.activate(attempt)
        self.assertEqual(first, self.activate(attempt))
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, "FULFILLED")
        self.assertEqual(self.order.commercial_fulfilled_attempt_id, attempt.pk)
        self.assertTrue(self.artist.sus.filter(pk=self.plan.pk).exists())
        self.assertEqual(SubscriptionPaymentContract.objects.count(), 1)
        self.assertEqual(active_subscription_ids(self.buyer.pk), [self.plan.pk])
        self.assertFalse(WebpayTransaction.objects.exists())

    def test_expiry_uses_original_duration(self):
        attempt = self.capture()
        self.plan.duracion_cantidad = 2
        self.plan.save(update_fields=["duracion_cantidad"])
        self.activate(attempt)
        period = subscription_periods(self.buyer.pk)[self.plan.pk]
        self.assertEqual(period["duration_count"], 1)
        expiry = calculate_subscription_expiry(period["starts_at"], 1, "meses")
        self.assertEqual(period["expires_at"], expiry)
        self.assertTrue(has_active_subscription(self.buyer.pk, self.plan.pk, expiry - timedelta(microseconds=1)))
        self.assertFalse(has_active_subscription(self.buyer.pk, self.plan.pk, expiry))

    @override_settings(PAYPAL_SUBSCRIPTION_ACTIVATION_ENABLED=False)
    def test_activation_disabled(self):
        with self.assertRaises(PaymentOrderError):
            self.activate(self.capture())
        self.assert_no_delivery()

    @override_settings(PAYPAL_COMMERCIAL_FULFILLMENT_ENABLED=False)
    def test_commercial_disabled(self):
        with self.assertRaises(PaymentOrderError):
            self.activate(self.capture())
        self.assert_no_delivery()

    def test_sandbox_rejected(self):
        with self.assertRaises(PaymentOrderError):
            self.activate(self.capture(environment="TEST"))
        self.assert_no_delivery()

    def test_foreign_buyer_rejected(self):
        with self.assertRaises(PaymentOrderError):
            self.activate(self.capture(), self.other)
        self.assert_no_delivery()

    def test_prepared_contract_does_not_grant_membership(self):
        attempt = self.capture()
        persist_paypal_subscription_contract(buyer_id=self.buyer.pk, attempt_id=attempt.public_id)
        self.assertFalse(has_active_subscription(self.buyer.pk, self.plan.pk))
        self.assertTrue(self.activate(attempt)["fulfilled"])

    def test_webpay_membership_blocks_activation(self):
        attempt = self.capture()
        persist_paypal_subscription_contract(buyer_id=self.buyer.pk, attempt_id=attempt.public_id)
        WebpayTransaction.objects.create(user=self.buyer, buy_order="ddpb90-activation-wp", session_id="fixture", amount=1190,
            suscripcion=self.plan, status="AUTHORIZED", fulfilled_at=timezone.now())
        with self.assertRaises(PaymentOrderError):
            self.activate(attempt)
        self.assert_no_delivery()

    def test_database_rejects_closure_without_prepared_contract(self):
        attempt = self.capture()
        with self.assertRaises(IntegrityError), transaction.atomic():
            PaymentOrder.objects.filter(pk=self.order.pk).update(status="FULFILLED",
                commercial_fulfilled_attempt=attempt, commercial_fulfilled_at=timezone.now())
        self.assert_no_delivery()

    def test_rollback_removes_activation_and_preparation(self):
        attempt = self.capture()
        with patch("app.paypal_subscription_activation._result", side_effect=RuntimeError("simulated rollback")):
            with self.assertRaises(RuntimeError):
                self.activate(attempt)
        self.assert_no_delivery()
        self.assertFalse(SubscriptionPaymentContract.objects.exists())
        self.assertTrue(self.activate(attempt)["fulfilled"])

    def test_fulfilled_order_cannot_be_reopened(self):
        self.activate(self.capture())
        with self.assertRaises(IntegrityError), transaction.atomic():
            PaymentOrder.objects.filter(pk=self.order.pk).update(status="REVIEW_REQUIRED",
                commercial_fulfilled_at=None, commercial_fulfilled_attempt=None)
        self.assertTrue(has_active_subscription(self.buyer.pk, self.plan.pk))
