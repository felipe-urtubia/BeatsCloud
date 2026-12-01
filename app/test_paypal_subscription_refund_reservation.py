from uuid import UUID, uuid4
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from . import test_paypal_subscription_breach_obligations as fixtures
from .models import PayPalSubscriptionRefundAttempt, PayPalSubscriptionBreachObligation, WebpayTransaction
from .paypal_subscription_refund_reservation import reserve_paypal_subscription_refund


@override_settings(PAYPAL_SANDBOX_ENABLED=False, PAYPAL_COMMERCIAL_FULFILLMENT_ENABLED=True,
                   PAYPAL_SUBSCRIPTION_ACTIVATION_ENABLED=True,
                   PAYPAL_SUBSCRIPTION_REFUND_RESERVATION_ENABLED=True)
class PayPalSubscriptionRefundReservationTests(TestCase):
    subscription = fixtures.PayPalSubscriptionBreachObligationTests.subscription
    capture = fixtures.PayPalSubscriptionBreachObligationTests.capture
    activate = fixtures.PayPalSubscriptionBreachObligationTests.activate
    post_report = fixtures.PayPalSubscriptionBreachObligationTests.post_report
    create_report = fixtures.PayPalSubscriptionBreachObligationTests.create_report
    raw_report = fixtures.PayPalSubscriptionBreachObligationTests.raw_report
    policy_order = fixtures.PayPalSubscriptionBreachObligationTests.policy_order
    resolved = fixtures.PayPalSubscriptionBreachObligationTests.resolved
    valid = fixtures.PayPalSubscriptionBreachObligationTests.valid
    register = fixtures.PayPalSubscriptionBreachObligationTests.register

    def setUp(self):
        fixtures.PayPalSubscriptionBreachObligationTests.setUp(self)
        self.obligation, _ = self.register(self.valid())

    def reserve(self, actor=None):
        return reserve_paypal_subscription_refund(obligation_id=self.obligation.pk,
            actor_id=(actor or self.staff).pk)

    def raw_reservation(self, **changes):
        fields = dict(obligation=self.obligation, capture_id=self.obligation.order.commercial_fulfilled_attempt_id,
                      reserved_by=self.staff, amount_minor=self.obligation.refund_amount_minor)
        fields.update(changes)
        return PayPalSubscriptionRefundAttempt.objects.create(**fields)

    def test_reservation_is_idempotent_and_preserves_capture(self):
        row, created = self.reserve()
        self.assertTrue(created)
        self.assertEqual(row.amount_minor, 119)
        self.assertIsInstance(row.request_id, UUID)
        self.assertEqual(row.capture_id, self.obligation.order.commercial_fulfilled_attempt_id)
        self.assertEqual(self.reserve(), (row, False))
        self.assertEqual(PayPalSubscriptionRefundAttempt.objects.count(), 1)
        self.assertEqual(PayPalSubscriptionBreachObligation.objects.count(), 1)
        self.assertFalse(WebpayTransaction.objects.exists())
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, "FULFILLED")
        self.assertTrue(self.artist.sus.filter(pk=self.plan.pk).exists())

    @override_settings(PAYPAL_SUBSCRIPTION_REFUND_RESERVATION_ENABLED=False)
    def test_disabled(self):
        with self.assertRaises(ValidationError):
            self.reserve()
        self.assertFalse(PayPalSubscriptionRefundAttempt.objects.exists())

    def test_non_admin_rejected(self):
        with self.assertRaises(ValidationError):
            self.reserve(self.other)
        self.assertFalse(PayPalSubscriptionRefundAttempt.objects.exists())

    def test_missing_obligation_rejected(self):
        with self.assertRaises(ValidationError):
            reserve_paypal_subscription_refund(obligation_id=9223372036854775807, actor_id=self.staff.pk)
        self.assertFalse(PayPalSubscriptionRefundAttempt.objects.exists())

    def test_database_rejects_wrong_amount(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.raw_reservation(amount_minor=1)

    def test_database_rejects_non_admin(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.raw_reservation(reserved_by=self.other)

    def test_database_rejects_nil_request_id(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.raw_reservation(request_id=UUID(int=0))

    def test_database_rejects_duplicate_reservation(self):
        self.reserve()
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.raw_reservation()
        self.assertEqual(PayPalSubscriptionRefundAttempt.objects.count(), 1)

    def test_database_rejects_mutation_and_deletion(self):
        row, _ = self.reserve()
        with self.assertRaises(IntegrityError), transaction.atomic():
            PayPalSubscriptionRefundAttempt.objects.filter(pk=row.pk).update(request_id=uuid4())
        with self.assertRaises(IntegrityError), transaction.atomic():
            PayPalSubscriptionRefundAttempt.objects.filter(pk=row.pk).delete()
        row.refresh_from_db()
        self.assertEqual(row.amount_minor, 119)
