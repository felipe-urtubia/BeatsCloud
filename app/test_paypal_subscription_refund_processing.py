from unittest.mock import Mock
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction, connection
from django.test import TransactionTestCase, override_settings
from . import test_paypal_subscription_refund_reservation as fixtures
from .models import PayPalSubscriptionRefundExecution
from .paypal_subscription_refund_processing import (
    process_paypal_subscription_refund, reconcile_paypal_subscription_refund,
)


@override_settings(PAYPAL_SANDBOX_ENABLED=False, PAYPAL_COMMERCIAL_FULFILLMENT_ENABLED=True,
                   PAYPAL_SUBSCRIPTION_ACTIVATION_ENABLED=True,
                   PAYPAL_SUBSCRIPTION_REFUND_RESERVATION_ENABLED=True,
                   PAYPAL_SUBSCRIPTION_REFUND_PROCESSING_ENABLED=True)
class PayPalSubscriptionRefundProcessingTests(TransactionTestCase):
    subscription = fixtures.PayPalSubscriptionRefundReservationTests.subscription
    capture = fixtures.PayPalSubscriptionRefundReservationTests.capture
    activate = fixtures.PayPalSubscriptionRefundReservationTests.activate
    post_report = fixtures.PayPalSubscriptionRefundReservationTests.post_report
    create_report = fixtures.PayPalSubscriptionRefundReservationTests.create_report
    raw_report = fixtures.PayPalSubscriptionRefundReservationTests.raw_report
    policy_order = fixtures.PayPalSubscriptionRefundReservationTests.policy_order
    resolved = fixtures.PayPalSubscriptionRefundReservationTests.resolved
    valid = fixtures.PayPalSubscriptionRefundReservationTests.valid
    register = fixtures.PayPalSubscriptionRefundReservationTests.register
    reserve = fixtures.PayPalSubscriptionRefundReservationTests.reserve

    def setUp(self):
        fixtures.PayPalSubscriptionRefundReservationTests.setUp(self)
        self.reservation, _ = self.reserve()
        self.gateway = Mock()
        self.evidence = dict(environment="LIVE", merchant_fingerprint=self.reservation.capture.merchant_fingerprint,
            capture_reference=self.reservation.capture.capture_reference, currency="USD",
            amount_minor=self.reservation.amount_minor, refund_reference="REFUNDTEST90", status="COMPLETED")
        self.gateway.submit.return_value = dict(self.evidence)
        self.gateway.lookup.return_value = dict(self.evidence)

    def process(self, actor=None):
        return process_paypal_subscription_refund(reservation_id=self.reservation.pk,
            actor_id=(actor or self.staff).pk, gateway=self.gateway)

    def reconcile(self):
        return reconcile_paypal_subscription_refund(reservation_id=self.reservation.pk,
            actor_id=self.staff.pk, gateway=self.gateway)

    @override_settings(PAYPAL_SUBSCRIPTION_REFUND_PROCESSING_ENABLED=False)
    def test_disabled(self):
        with self.assertRaises(ValidationError):
            self.process()
        self.gateway.submit.assert_not_called()
        self.assertFalse(PayPalSubscriptionRefundExecution.objects.exists())

    def test_non_admin(self):
        with self.assertRaises(ValidationError):
            self.process(self.other)
        self.gateway.submit.assert_not_called()

    def test_requires_independent_transaction(self):
        with transaction.atomic(), self.assertRaises(ValidationError):
            self.process()
        self.gateway.submit.assert_not_called()

    def test_verified_confirmation_is_idempotent(self):
        def submit(**kwargs):
            self.assertFalse(connection.in_atomic_block)
            self.assertEqual(kwargs["request_id"], str(self.reservation.request_id))
            self.assertEqual(PayPalSubscriptionRefundExecution.objects.get().status, "PROCESSING")
            return dict(self.evidence)
        self.gateway.submit.side_effect = submit
        self.assertEqual(self.process(), "CONFIRMED")
        self.assertEqual(self.process(), "CONFIRMED")
        self.assertEqual(self.reconcile(), "CONFIRMED")
        self.gateway.submit.assert_called_once()
        self.gateway.lookup.assert_called_once_with("REFUNDTEST90")
        self.assertIsNotNone(PayPalSubscriptionRefundExecution.objects.get().confirmed_at)

    def test_unknown_outcome_never_resubmitted(self):
        self.gateway.submit.side_effect = TimeoutError()
        self.assertEqual(self.process(), "REVIEW_REQUIRED")
        self.assertEqual(self.process(), "REVIEW_REQUIRED")
        self.assertEqual(self.reconcile(), "REVIEW_REQUIRED")
        self.gateway.submit.assert_called_once()
        self.gateway.lookup.assert_not_called()

    def test_pending_then_read_only_reconciliation(self):
        self.gateway.lookup.return_value = dict(self.evidence, status="PENDING")
        self.assertEqual(self.process(), "REVIEW_REQUIRED")
        self.gateway.lookup.return_value = dict(self.evidence)
        self.assertEqual(self.reconcile(), "CONFIRMED")
        self.gateway.submit.assert_called_once()
        self.assertEqual(self.gateway.lookup.call_count, 2)

    def test_mismatched_confirmation_not_accepted(self):
        for field, value in (("amount_minor", 1), ("currency", "CLP"), ("merchant_fingerprint", "b" * 64),
                             ("capture_reference", "OTHER"), ("refund_reference", "OTHER"), ("environment", "TEST")):
            self.gateway.lookup.return_value = dict(self.evidence, **{field: value})
            result = self.process() if not PayPalSubscriptionRefundExecution.objects.exists() else self.reconcile()
            self.assertEqual(result, "REVIEW_REQUIRED", field)
        self.gateway.submit.assert_called_once()
        self.assertIsNone(PayPalSubscriptionRefundExecution.objects.get().confirmed_at)

    def test_database_protects_execution(self):
        self.assertEqual(self.process(), "CONFIRMED")
        with self.assertRaises(IntegrityError), transaction.atomic():
            PayPalSubscriptionRefundExecution.objects.update(refund_reference="OTHER")
        with self.assertRaises(IntegrityError), transaction.atomic():
            PayPalSubscriptionRefundExecution.objects.all().delete()

    def test_crash_after_claim_no_resubmit(self):
        PayPalSubscriptionRefundExecution.objects.create(reservation=self.reservation)
        self.assertEqual(self.process(), "PROCESSING")
        self.assertEqual(self.reconcile(), "PROCESSING")
        self.gateway.submit.assert_not_called()
        self.gateway.lookup.assert_not_called()
