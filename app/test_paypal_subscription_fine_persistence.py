import time
from decimal import Decimal
from unittest.mock import patch
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from . import test_paypal_subscription_fine_quote as fixtures
from .models import (PaymentAttempt, PayPalSubscriptionFinePaymentIntent,
                     PayPalSubscriptionRefundAttempt, SubscriptionFinePayment)
from .paypal_subscription_fine_persistence import persist_paypal_subscription_fine_quote


@override_settings(PAYPAL_SANDBOX_ENABLED=False, PAYPAL_COMMERCIAL_FULFILLMENT_ENABLED=True,
                   PAYPAL_SUBSCRIPTION_ACTIVATION_ENABLED=True, PAYPAL_SUBSCRIPTION_FINE_RESERVATION_ENABLED=True,
                   PAYPAL_SUBSCRIPTION_FINE_QUOTE_ENABLED=True, PAYPAL_SUBSCRIPTION_FINE_CLP_PER_USD="1000")
class PayPalSubscriptionFinePersistenceTests(TestCase):
    subscription = fixtures.PayPalSubscriptionFineQuoteTests.subscription
    capture = fixtures.PayPalSubscriptionFineQuoteTests.capture
    activate = fixtures.PayPalSubscriptionFineQuoteTests.activate
    post_report = fixtures.PayPalSubscriptionFineQuoteTests.post_report
    create_report = fixtures.PayPalSubscriptionFineQuoteTests.create_report
    raw_report = fixtures.PayPalSubscriptionFineQuoteTests.raw_report
    policy_order = fixtures.PayPalSubscriptionFineQuoteTests.policy_order
    resolved = fixtures.PayPalSubscriptionFineQuoteTests.resolved
    valid = fixtures.PayPalSubscriptionFineQuoteTests.valid
    register = fixtures.PayPalSubscriptionFineQuoteTests.register
    reserve = fixtures.PayPalSubscriptionFineQuoteTests.reserve
    quote = fixtures.PayPalSubscriptionFineQuoteTests.quote
    verify = fixtures.PayPalSubscriptionFineQuoteTests.verify

    def setUp(self):
        fixtures.PayPalSubscriptionFineQuoteTests.setUp(self)
        self.token = self.quote()["quote_token"]

    def persist(self, **changes):
        fields = dict(reservation_id=self.reservation.pk, payer_id=self.payer_id, quote_token=self.token)
        fields.update(changes)
        return persist_paypal_subscription_fine_quote(**fields)

    def raw_intent(self, **changes):
        fields = dict(reservation=self.reservation, amount_clp=5000, amount_minor=500,
                      currency="USD", rate_clp_per_usd=Decimal("1000"))
        fields.update(changes)
        return PayPalSubscriptionFinePaymentIntent.objects.create(**fields)

    def test_persists_once_without_payment(self):
        count = PaymentAttempt.objects.count()
        row, created = self.persist()
        self.assertTrue(created)
        self.assertEqual(row.amount_clp, 5000)
        self.assertEqual(row.amount_minor, 500)
        self.assertEqual(row.currency, "USD")
        self.assertEqual(row.rate_clp_per_usd, Decimal("1000"))
        self.assertEqual(self.persist(), (row, False))
        self.assertEqual(PayPalSubscriptionFinePaymentIntent.objects.count(), 1)
        self.assertEqual(PaymentAttempt.objects.count(), count)
        self.assertFalse(SubscriptionFinePayment.objects.exists())
        self.assertFalse(PayPalSubscriptionRefundAttempt.objects.exists())

    def test_either_flag_disabled(self):
        for flag in ("PAYPAL_SUBSCRIPTION_FINE_RESERVATION_ENABLED", "PAYPAL_SUBSCRIPTION_FINE_QUOTE_ENABLED"):
            with override_settings(**{flag: False}), self.assertRaises(ValidationError):
                self.persist()
        self.assertFalse(PayPalSubscriptionFinePaymentIntent.objects.exists())

    def test_other_payer_and_invalid_reservation_rejected(self):
        for changes in (dict(payer_id=self.buyer.pk), dict(payer_id=self.other.pk),
                        dict(reservation_id=True), dict(reservation_id=9223372036854775807)):
            with self.assertRaises(ValidationError):
                self.persist(**changes)
        self.assertFalse(PayPalSubscriptionFinePaymentIntent.objects.exists())

    def test_tampered_or_expired_token_rejected(self):
        with self.assertRaises(ValidationError):
            self.persist(quote_token=self.token + "x")
        future = time.time() + 301
        with patch("django.core.signing.time.time", return_value=future), self.assertRaises(ValidationError):
            self.persist()
        self.assertFalse(PayPalSubscriptionFinePaymentIntent.objects.exists())

    def test_inactive_producer_rejected(self):
        from django.contrib.auth import get_user_model
        get_user_model().objects.filter(pk=self.payer_id).update(is_active=False)
        with self.assertRaises(ValidationError):
            self.persist()

    def test_new_rate_cannot_replace_accepted_terms(self):
        with override_settings(PAYPAL_SUBSCRIPTION_FINE_CLP_PER_USD="2000"):
            row, _ = self.persist()
            self.assertEqual(row.amount_minor, 500)
            self.assertEqual(self.persist(), (row, False))
            new_token = self.quote()["quote_token"]
            with self.assertRaises(ValidationError):
                self.persist(quote_token=new_token)
        row.refresh_from_db()
        self.assertEqual(row.rate_clp_per_usd, Decimal("1000"))

    def test_database_rejects_wrong_amount_currency_and_rate(self):
        for changes in (dict(amount_clp=1), dict(amount_minor=499), dict(currency="CLP"),
                        dict(rate_clp_per_usd=Decimal("0.5"))):
            with self.assertRaises(IntegrityError), transaction.atomic():
                self.raw_intent(**changes)
        self.assertFalse(PayPalSubscriptionFinePaymentIntent.objects.exists())

    def test_database_rejects_duplicate(self):
        self.persist()
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.raw_intent()

    def test_database_rejects_update_and_delete(self):
        row, _ = self.persist()
        with self.assertRaises(IntegrityError), transaction.atomic():
            PayPalSubscriptionFinePaymentIntent.objects.filter(pk=row.pk).update(amount_minor=501)
        with self.assertRaises(IntegrityError), transaction.atomic():
            PayPalSubscriptionFinePaymentIntent.objects.filter(pk=row.pk).delete()
        row.refresh_from_db()
        self.assertEqual(row.amount_minor, 500)

    @override_settings(PAYPAL_SUBSCRIPTION_FINE_CLP_PER_USD="1600")
    def test_database_accepts_exact_half_up_rounding(self):
        row, _ = self.persist(quote_token=self.quote()["quote_token"])
        self.assertEqual(row.amount_minor, 313)
