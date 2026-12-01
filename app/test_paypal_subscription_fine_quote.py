import time
from unittest.mock import patch
from django.core import signing
from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings
from . import test_paypal_subscription_fine_reservation as fixtures
from .models import PaymentAttempt, PayPalSubscriptionFineReservation, SubscriptionFinePayment
from .paypal_subscription_fine_quote import (SALT, quote_paypal_subscription_fine,
    verify_paypal_subscription_fine_quote)


@override_settings(PAYPAL_SANDBOX_ENABLED=False, PAYPAL_COMMERCIAL_FULFILLMENT_ENABLED=True,
                   PAYPAL_SUBSCRIPTION_ACTIVATION_ENABLED=True, PAYPAL_SUBSCRIPTION_FINE_RESERVATION_ENABLED=True,
                   PAYPAL_SUBSCRIPTION_FINE_QUOTE_ENABLED=True, PAYPAL_SUBSCRIPTION_FINE_CLP_PER_USD="1000")
class PayPalSubscriptionFineQuoteTests(TestCase):
    subscription = fixtures.PayPalSubscriptionFineReservationTests.subscription
    capture = fixtures.PayPalSubscriptionFineReservationTests.capture
    activate = fixtures.PayPalSubscriptionFineReservationTests.activate
    post_report = fixtures.PayPalSubscriptionFineReservationTests.post_report
    create_report = fixtures.PayPalSubscriptionFineReservationTests.create_report
    raw_report = fixtures.PayPalSubscriptionFineReservationTests.raw_report
    policy_order = fixtures.PayPalSubscriptionFineReservationTests.policy_order
    resolved = fixtures.PayPalSubscriptionFineReservationTests.resolved
    valid = fixtures.PayPalSubscriptionFineReservationTests.valid
    register = fixtures.PayPalSubscriptionFineReservationTests.register
    reserve = fixtures.PayPalSubscriptionFineReservationTests.reserve

    def setUp(self):
        fixtures.PayPalSubscriptionFineReservationTests.setUp(self)
        self.reservation, _ = self.reserve()

    def quote(self, **changes):
        fields = dict(reservation_id=self.reservation.pk, payer_id=self.payer_id)
        fields.update(changes)
        return quote_paypal_subscription_fine(**fields)

    def verify(self, token, **changes):
        fields = dict(reservation_id=self.reservation.pk, payer_id=self.payer_id, quote_token=token)
        fields.update(changes)
        return verify_paypal_subscription_fine_quote(**fields)

    def test_quote_and_verify_no_writes(self):
        count = PaymentAttempt.objects.count()
        from django.db import connection
        from django.test.utils import CaptureQueriesContext
        with CaptureQueriesContext(connection) as queries:
            quote = self.quote()
        self.assertTrue(queries.captured_queries)
        self.assertTrue(all(q["sql"].lstrip().upper().startswith("SELECT") for q in queries.captured_queries))
        terms = self.verify(quote["quote_token"])
        self.assertEqual(terms["amount_clp"], 5000)
        self.assertEqual(terms["amount_minor"], 500)
        self.assertEqual(terms["currency"], "USD")
        self.assertEqual(terms["request_id"], str(self.reservation.request_id))
        self.assertFalse(quote["payment_created"])
        self.assertEqual(PaymentAttempt.objects.count(), count)
        self.assertEqual(PayPalSubscriptionFineReservation.objects.count(), 1)
        self.assertFalse(SubscriptionFinePayment.objects.exists())

    @override_settings(PAYPAL_SUBSCRIPTION_FINE_QUOTE_ENABLED=False)
    def test_disabled(self):
        with self.assertRaises(ValidationError):
            self.quote()
        with self.assertRaises(ValidationError):
            self.verify("invalid")

    def test_missing_and_invalid_rate(self):
        for rate in ("", "0", "100001", "NaN", "1e3", "1000.1234567", 1000, True):
            with override_settings(PAYPAL_SUBSCRIPTION_FINE_CLP_PER_USD=rate):
                with self.assertRaises(ValidationError):
                    self.quote()

    @override_settings(PAYPAL_SUBSCRIPTION_FINE_CLP_PER_USD="1600")
    def test_half_up_rounding(self):
        self.assertEqual(self.quote()["amount_minor"], 313)

    def test_rate_change_does_not_change_signed_terms(self):
        old = self.quote()
        with override_settings(PAYPAL_SUBSCRIPTION_FINE_CLP_PER_USD="2000"):
            self.assertEqual(self.quote()["amount_minor"], 250)
            self.assertEqual(self.verify(old["quote_token"])["amount_minor"], 500)

    def test_other_payer_denied(self):
        quote = self.quote()
        for payer in (self.buyer.pk, self.other.pk, self.staff.pk):
            with self.assertRaises(ValidationError):
                self.quote(payer_id=payer)
            with self.assertRaises(ValidationError):
                self.verify(quote["quote_token"], payer_id=payer)

    def test_invalid_reservation(self):
        for value in (True, "1", 9223372036854775807):
            with self.assertRaises(ValidationError):
                self.quote(reservation_id=value)

    def test_tampered_signature_rejected(self):
        token = self.quote()["quote_token"]
        with self.assertRaises(ValidationError):
            self.verify(token + "x")

    def test_signed_wrong_terms_rejected(self):
        token = self.quote()["quote_token"]
        terms = self.verify(token)
        for key, value in (("amount_minor", 1), ("payer_id", self.buyer.pk), ("kind", "CART"),
                           ("request_id", "other"), ("currency", "CLP")):
            forged = signing.dumps({**terms, key: value}, salt=SALT)
            with self.assertRaises(ValidationError):
                self.verify(forged)

    def test_expired_quote_rejected(self):
        token = self.quote()["quote_token"]
        future = time.time() + 301
        with patch("django.core.signing.time.time", return_value=future):
            with self.assertRaises(ValidationError):
                self.verify(token)

    def test_inactive_producer_rejected_after_quote(self):
        from django.contrib.auth import get_user_model
        token = self.quote()["quote_token"]
        get_user_model().objects.filter(pk=self.payer_id).update(is_active=False)
        with self.assertRaises(ValidationError):
            self.verify(token)
