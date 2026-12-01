from uuid import UUID, uuid4
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from . import test_paypal_subscription_breach_obligations as fixtures
from .models import PayPalSubscriptionFineReservation, PayPalSubscriptionRefundAttempt, WebpayTransaction, SubscriptionFinePayment, PaymentAttempt
from .paypal_subscription_fine_reservation import reserve_paypal_subscription_fine


@override_settings(PAYPAL_SANDBOX_ENABLED=False, PAYPAL_COMMERCIAL_FULFILLMENT_ENABLED=True,
                   PAYPAL_SUBSCRIPTION_ACTIVATION_ENABLED=True, PAYPAL_SUBSCRIPTION_FINE_RESERVATION_ENABLED=True)
class PayPalSubscriptionFineReservationTests(TestCase):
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
        self.payer_id = self.producer.user_id

    def reserve(self, **changes):
        fields = dict(obligation_id=self.obligation.pk, payer_id=self.payer_id, expected_amount_clp=5000)
        fields.update(changes)
        return reserve_paypal_subscription_fine(**fields)

    def raw_reservation(self, **changes):
        fields = dict(obligation=self.obligation, payer_id=self.payer_id, amount_clp=5000)
        fields.update(changes)
        return PayPalSubscriptionFineReservation.objects.create(**fields)

    def test_idempotent_without_payment_or_refund(self):
        count = PaymentAttempt.objects.count()
        row, created = self.reserve()
        self.assertTrue(created)
        self.assertIsInstance(row.request_id, UUID)
        self.assertEqual(row.amount_clp, 5000)
        self.assertEqual(row.payer_id, self.payer_id)
        self.assertEqual(self.reserve(), (row, False))
        self.assertEqual(PayPalSubscriptionFineReservation.objects.count(), 1)
        self.assertEqual(PaymentAttempt.objects.count(), count)
        self.assertFalse(WebpayTransaction.objects.exists())
        self.assertFalse(SubscriptionFinePayment.objects.exists())
        self.assertFalse(PayPalSubscriptionRefundAttempt.objects.exists())
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, "FULFILLED")

    @override_settings(PAYPAL_SUBSCRIPTION_FINE_RESERVATION_ENABLED=False)
    def test_disabled(self):
        with self.assertRaises(ValidationError):
            self.reserve()

    def test_wrong_payer(self):
        for payer_id in (self.buyer.pk, self.other.pk, self.staff.pk):
            with self.assertRaises(ValidationError):
                self.reserve(payer_id=payer_id)
        self.assertFalse(PayPalSubscriptionFineReservation.objects.exists())

    def test_wrong_amount_or_type(self):
        for amount in (1, True, 5000.0, "5000"):
            with self.assertRaises(ValidationError):
                self.reserve(expected_amount_clp=amount)

    def test_inactive_producer(self):
        from django.contrib.auth import get_user_model
        get_user_model().objects.filter(pk=self.payer_id).update(is_active=False)
        with self.assertRaises(ValidationError):
            self.reserve()

    def test_missing_obligation(self):
        with self.assertRaises(ValidationError):
            self.reserve(obligation_id=9223372036854775807)

    def test_database_rejects_wrong_payer_or_amount(self):
        for changes in (dict(payer_id=self.buyer.pk), dict(amount_clp=1), dict(request_id=UUID(int=0))):
            with self.assertRaises(IntegrityError), transaction.atomic():
                self.raw_reservation(**changes)

    def test_database_rejects_duplicate(self):
        self.reserve()
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.raw_reservation()

    def test_database_rejects_mutation_and_deletion(self):
        row, _ = self.reserve()
        with self.assertRaises(IntegrityError), transaction.atomic():
            PayPalSubscriptionFineReservation.objects.filter(pk=row.pk).update(request_id=uuid4())
        with self.assertRaises(IntegrityError), transaction.atomic():
            PayPalSubscriptionFineReservation.objects.filter(pk=row.pk).delete()
        row.refresh_from_db()
        self.assertEqual(row.amount_clp, 5000)
