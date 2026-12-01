"""Membership refund effects with a simulated gateway and isolated PostgreSQL."""
from datetime import timedelta
from decimal import Decimal
from django.test import TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from . import test_paypal_subscription_refund_processing as fixtures
from .models import PaymentOrder, PaymentAttempt, PayPalSubscriptionRefundExecution, WebpayTransaction
from .paypal_subscription_activation import activate_paypal_subscription
from .subscription_membership import active_subscription_ids, has_active_subscription, subscription_periods
from .paypal_subscription_records_api import _serialize


@override_settings(PAYPAL_SANDBOX_ENABLED=False, PAYPAL_COMMERCIAL_FULFILLMENT_ENABLED=True,
                   PAYPAL_SUBSCRIPTION_ACTIVATION_ENABLED=True,
                   PAYPAL_SUBSCRIPTION_REFUND_RESERVATION_ENABLED=True,
                   PAYPAL_SUBSCRIPTION_REFUND_PROCESSING_ENABLED=True)
class PayPalSubscriptionRefundMembershipTests(TransactionTestCase):
    subscription = fixtures.PayPalSubscriptionRefundProcessingTests.subscription
    capture = fixtures.PayPalSubscriptionRefundProcessingTests.capture
    activate = fixtures.PayPalSubscriptionRefundProcessingTests.activate
    post_report = fixtures.PayPalSubscriptionRefundProcessingTests.post_report
    create_report = fixtures.PayPalSubscriptionRefundProcessingTests.create_report
    raw_report = fixtures.PayPalSubscriptionRefundProcessingTests.raw_report
    policy_order = fixtures.PayPalSubscriptionRefundProcessingTests.policy_order
    resolved = fixtures.PayPalSubscriptionRefundProcessingTests.resolved
    valid = fixtures.PayPalSubscriptionRefundProcessingTests.valid
    register = fixtures.PayPalSubscriptionRefundProcessingTests.register
    reserve = fixtures.PayPalSubscriptionRefundProcessingTests.reserve
    process = fixtures.PayPalSubscriptionRefundProcessingTests.process
    reconcile = fixtures.PayPalSubscriptionRefundProcessingTests.reconcile

    def setUp(self):
        fixtures.PayPalSubscriptionRefundProcessingTests.setUp(self)
        self.order.refresh_from_db()
        self.assertTrue(self.active())

    def active(self, now=None):
        return has_active_subscription(self.buyer.pk, self.plan.pk, now)

    def test_reservation_does_not_revoke(self):
        self.assertTrue(self.active())
        self.assertFalse(PayPalSubscriptionRefundExecution.objects.exists())

    def test_pending_then_reconciliation_revokes(self):
        self.gateway.lookup.return_value = dict(self.evidence, status="PENDING")
        self.assertEqual(self.process(), "REVIEW_REQUIRED")
        self.assertTrue(self.active())
        self.gateway.lookup.return_value = dict(self.evidence)
        self.assertEqual(self.reconcile(), "CONFIRMED")
        self.assertFalse(self.active())
        self.gateway.submit.assert_called_once()

    def test_unknown_outcome_does_not_revoke(self):
        self.gateway.submit.side_effect = TimeoutError()
        self.assertEqual(self.process(), "REVIEW_REQUIRED")
        self.assertTrue(self.active())

    def test_confirmed_refund_revokes_at_exact_boundary(self):
        self.assertEqual(self.process(), "CONFIRMED")
        date = PayPalSubscriptionRefundExecution.objects.get().confirmed_at
        self.assertTrue(self.active(date - timedelta(microseconds=1)))
        self.assertFalse(self.active(date))
        self.assertNotIn(self.plan.pk, active_subscription_ids(self.buyer.pk))
        self.assertFalse(subscription_periods(self.buyer.pk)[self.plan.pk]["active"])
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, "FULFILLED")

    def test_newer_webpay_contract_remains_active(self):
        self.assertEqual(self.process(), "CONFIRMED")
        WebpayTransaction.objects.create(user=self.buyer, buy_order="ddpb90-refund-renewal-wp",
            session_id="fixture", amount=1190, suscripcion=self.plan,
            status="AUTHORIZED", fulfilled_at=timezone.now())
        self.assertTrue(self.active())
        self.assertIn(self.plan.pk, active_subscription_ids(self.buyer.pk))

    def test_newer_paypal_contract_remains_active(self):
        self.assertEqual(self.process(), "CONFIRMED")
        order = PaymentOrder.objects.create(buyer=self.buyer, kind="SUBSCRIPTION", currency="CLP",
            subscription=self.plan, amount_clp=self.order.amount_clp,
            subscription_snapshot=self.order.subscription_snapshot, status="REVIEW_REQUIRED")
        attempt = PaymentAttempt.objects.create(order=order, provider="PAYPAL", environment="LIVE",
            merchant_fingerprint="a" * 64, currency="USD", amount_minor=119,
            exchange_rate_clp_per_usd=Decimal("1000"), status="CAPTURED",
            provider_reference="REFUNDRENEWALORDER90", capture_reference="REFUNDRENEWALCAPTURE90",
            capture_verified_at=timezone.now())
        result = activate_paypal_subscription(buyer_id=self.buyer.pk, attempt_id=attempt.public_id)
        self.assertTrue(result["commercial_entitlements_granted"])
        self.assertTrue(self.active())
        self.assertEqual(self.reconcile(), "CONFIRMED")
        self.assertTrue(self.active())

    def test_receipt_preserves_payment_and_marks_refund(self):
        self.assertEqual(self.process(), "CONFIRMED")
        date = PayPalSubscriptionRefundExecution.objects.get().confirmed_at
        self.client.force_login(self.buyer)
        response = self.client.get(reverse("api_ddpb90_paypal_subscription_receipt", kwargs={"order_id":self.order.public_id}))
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["amount_minor"], 119)
        self.assertTrue(data["refund_confirmed"])
        self.assertEqual(data["refund_confirmed_at"], date.isoformat())
        self.assertTrue(data["within_contract_period"])
        self.assertFalse(data["contract_eligible"])
        self.assertFalse(_serialize(self.order, date - timedelta(microseconds=1))["refund_confirmed"])

    def test_replayed_activation_does_not_grant_refunded_contract(self):
        self.assertEqual(self.process(), "CONFIRMED")
        result = activate_paypal_subscription(buyer_id=self.buyer.pk,
            attempt_id=self.reservation.capture.public_id)
        self.assertTrue(result["fulfilled"])
        self.assertTrue(result["refund_confirmed"])
        self.assertFalse(result["commercial_entitlements_granted"])
        self.assertFalse(self.active())
