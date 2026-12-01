from unittest.mock import Mock
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction, connection
from django.test import TransactionTestCase, override_settings
from . import test_paypal_subscription_fine_order as fixtures
from .models import PayPalSubscriptionFineCapture, PaymentAttempt, SubscriptionFinePayment
from .paypal_subscription_fine_capture import capture_paypal_subscription_fine, reconcile_paypal_subscription_fine, _claim


@override_settings(PAYPAL_SANDBOX_ENABLED=False, PAYPAL_COMMERCIAL_FULFILLMENT_ENABLED=True,
                   PAYPAL_SUBSCRIPTION_ACTIVATION_ENABLED=True, PAYPAL_SUBSCRIPTION_FINE_RESERVATION_ENABLED=True,
                   PAYPAL_SUBSCRIPTION_FINE_QUOTE_ENABLED=True, PAYPAL_SUBSCRIPTION_FINE_CLP_PER_USD="1000",
                   PAYPAL_SUBSCRIPTION_FINE_ORDER_ENABLED=True, PAYPAL_SUBSCRIPTION_FINE_CAPTURE_ENABLED=True)
class PayPalSubscriptionFineCaptureTests(TransactionTestCase):
    subscription = fixtures.PayPalSubscriptionFineOrderTests.subscription
    capture = fixtures.PayPalSubscriptionFineOrderTests.capture
    activate = fixtures.PayPalSubscriptionFineOrderTests.activate
    post_report = fixtures.PayPalSubscriptionFineOrderTests.post_report
    create_report = fixtures.PayPalSubscriptionFineOrderTests.create_report
    raw_report = fixtures.PayPalSubscriptionFineOrderTests.raw_report
    policy_order = fixtures.PayPalSubscriptionFineOrderTests.policy_order
    resolved = fixtures.PayPalSubscriptionFineOrderTests.resolved
    valid = fixtures.PayPalSubscriptionFineOrderTests.valid
    register = fixtures.PayPalSubscriptionFineOrderTests.register
    reserve = fixtures.PayPalSubscriptionFineOrderTests.reserve
    quote = fixtures.PayPalSubscriptionFineOrderTests.quote
    verify = fixtures.PayPalSubscriptionFineOrderTests.verify
    persist = fixtures.PayPalSubscriptionFineOrderTests.persist
    evidence = fixtures.PayPalSubscriptionFineOrderTests.evidence
    create = fixtures.PayPalSubscriptionFineOrderTests.create

    def setUp(self):
        fixtures.PayPalSubscriptionFineOrderTests.setUp(self)
        self.order = self.create()
        self.gateway = Mock()
        self.completed = False
        self.gateway.lookup.side_effect = self.lookup_evidence
        self.gateway.capture.side_effect = self.capture_evidence

    def lookup_evidence(self, **terms):
        self.assertFalse(connection.in_atomic_block)
        self.assertEqual(terms["provider_reference"], "FINEORDER90")
        self.assertEqual(terms["amount_minor"], 500)
        captures = [dict(capture_reference="FINECAPTURE90", status="COMPLETED", final_capture=True,
                         amount_minor=500, currency="USD", refunds=[])] if self.completed else []
        return dict(terms, status="COMPLETED" if self.completed else "APPROVED", captures=captures)

    def capture_evidence(self, request_id, **terms):
        self.assertFalse(connection.in_atomic_block)
        self.assertEqual(request_id, "capf-" + self.reservation.request_id.hex)
        self.assertEqual(PayPalSubscriptionFineCapture.objects.get().status, "PROCESSING")
        self.completed = True
        return self.lookup_evidence(**terms)

    def run_capture(self, **changes):
        args = dict(order_id=self.order.pk, payer_id=self.payer_id, gateway=self.gateway)
        args.update(changes)
        return capture_paypal_subscription_fine(**args)

    def recover(self):
        return reconcile_paypal_subscription_fine(order_id=self.order.pk, payer_id=self.payer_id, gateway=self.gateway)

    def test_confirmed_once_no_fake_webpay(self):
        count = PaymentAttempt.objects.count()
        row = self.run_capture()
        self.assertEqual(row.status, "CONFIRMED")
        self.assertEqual(row.capture_reference, "FINECAPTURE90")
        self.assertEqual(self.run_capture().pk, row.pk)
        self.assertEqual(self.recover().pk, row.pk)
        self.gateway.capture.assert_called_once()
        self.assertEqual(PaymentAttempt.objects.count(), count)
        self.assertFalse(SubscriptionFinePayment.objects.exists())

    def test_disabled(self):
        with override_settings(PAYPAL_SUBSCRIPTION_FINE_CAPTURE_ENABLED=False), self.assertRaises(ValidationError):
            self.run_capture()
        self.gateway.lookup.assert_not_called()
        self.gateway.capture.assert_not_called()

    def test_foreign_payer(self):
        with self.assertRaises(ValidationError):
            self.run_capture(payer_id=self.buyer.pk)
        self.gateway.lookup.assert_not_called()

    def test_not_approved_no_claim(self):
        self.gateway.lookup.side_effect = lambda **terms: dict(terms, status="CREATED", captures=[])
        with self.assertRaises(ValidationError):
            self.run_capture()
        self.assertFalse(PayPalSubscriptionFineCapture.objects.exists())
        self.gateway.capture.assert_not_called()

    def test_wrong_merchant_no_claim(self):
        self.gateway.lookup.side_effect = lambda **terms: dict(self.lookup_evidence(**terms), merchant_fingerprint="b"*64)
        with self.assertRaises(ValidationError):
            self.run_capture()
        self.gateway.capture.assert_not_called()

    def test_timeout_no_repeat_and_read_only_recovery(self):
        self.gateway.capture.side_effect = TimeoutError()
        self.assertEqual(self.run_capture().status, "REVIEW_REQUIRED")
        self.assertEqual(self.run_capture().status, "REVIEW_REQUIRED")
        self.completed = True
        self.assertEqual(self.recover().status, "CONFIRMED")
        self.gateway.capture.assert_called_once()

    def test_wrong_amount_requires_review(self):
        def wrong(request_id, **terms):
            result = self.capture_evidence(request_id, **terms)
            result["captures"][0]["amount_minor"] = 1
            return result
        self.gateway.capture.side_effect = wrong
        self.assertEqual(self.run_capture().status, "REVIEW_REQUIRED")

    def test_missing_claim_cannot_reconcile(self):
        self.completed = True
        with self.assertRaises(ValidationError):
            self.recover()
        self.gateway.lookup.assert_not_called()

    def test_crash_after_claim_never_repeats(self):
        row, created = _claim(self.order.pk)
        self.assertTrue(created)
        self.assertEqual(self.run_capture().status, "PROCESSING")
        self.gateway.capture.assert_not_called()
        self.completed = True
        self.assertEqual(self.recover().status, "CONFIRMED")

    def test_independent_transaction_required(self):
        with transaction.atomic(), self.assertRaises(ValidationError):
            self.run_capture()
        self.gateway.lookup.assert_not_called()

    def test_database_guards_direct_confirmation_and_mutation(self):
        from django.utils import timezone
        with self.assertRaises(IntegrityError), transaction.atomic():
            PayPalSubscriptionFineCapture.objects.create(order=self.order, status="CONFIRMED",
                capture_reference="FAKE", verified_at=timezone.now())
        row = self.run_capture()
        with self.assertRaises(IntegrityError), transaction.atomic():
            PayPalSubscriptionFineCapture.objects.filter(pk=row.pk).update(capture_reference="OTHER")
        with self.assertRaises(IntegrityError), transaction.atomic():
            PayPalSubscriptionFineCapture.objects.filter(pk=row.pk).delete()
        with self.assertRaises(IntegrityError), transaction.atomic():
            PayPalSubscriptionFineCapture.objects.create(order=self.order)

    def test_multiple_captures_not_confirmed(self):
        def duplicate(request_id, **terms):
            result = self.capture_evidence(request_id, **terms)
            result["captures"].append(dict(result["captures"][0]))
            return result
        self.gateway.capture.side_effect = duplicate
        self.assertEqual(self.run_capture().status, "REVIEW_REQUIRED")
