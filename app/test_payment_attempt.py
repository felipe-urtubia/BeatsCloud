from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import DataError, IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone
from unittest.mock import patch

from .models import PaymentOrder, PaymentAttempt, WebpayTransaction
from .payment_checkout_conflicts import CheckoutConflict, require_no_unresolved_webpay
from .webpay_checkout_guard import PaymentStartBlocked, create_pending_webpay_order


class PaymentAttemptTests(TestCase):
    def setUp(self):
        self.buyer = User.objects.create_user(username="ddpb90-attempt-buyer")
        self.other = User.objects.create_user(username="ddpb90-attempt-other")
        self.snapshot = [{"venta_id": 1, "track_id": 1, "precio": 1000, "iva": 190}]
        self.order = self.new_order(self.buyer)

    def new_order(self, buyer):
        return PaymentOrder.objects.create(buyer=buyer, kind="CART", amount_clp=1190, cart_snapshot=self.snapshot)

    def attempt(self, **changes):
        data = dict(order=self.order, provider="PAYPAL", environment="TEST", merchant_fingerprint="a" * 64, currency="USD", amount_minor=125)
        data.update(changes)
        return PaymentAttempt(**data)

    def create(self, **changes):
        obj = self.attempt(**changes)
        obj.full_clean()
        obj.save(force_insert=True)
        return obj

    def rejects_db(self, **changes):
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.attempt(**changes).save(force_insert=True)

    def test_reservation(self):
        obj = self.create()
        self.assertEqual(obj.status, "STARTING")
        self.assertIsNone(obj.provider_reference)
        self.assertFalse(WebpayTransaction.objects.exists())

    def test_mercado_pago_amount(self):
        self.create(provider="MERCADO_PAGO", currency="CLP", amount_minor=1190)

    def test_mercado_pago_wrong_amount(self):
        with self.assertRaises(ValidationError):
            self.attempt(provider="MERCADO_PAGO", currency="CLP", amount_minor=1191).full_clean()

    def test_invalid_origin_currency_and_amount(self):
        for changes in ({"provider":"FAKE"}, {"environment":"FAKE"}, {"merchant_fingerprint":"x"*64}, {"currency":"CLP"}, {"amount_minor":0}, {"amount_minor":1000000000000}, {"status":"AUTHORIZED"}):
            with self.subTest(changes=changes):
                self.rejects_db(**changes)
        # Oversized values fail before the database check constraint.
        with self.assertRaises(DataError), transaction.atomic():
            self.attempt(environment="UNKNOWN").save(force_insert=True)

    def test_pending_requires_reference(self):
        self.rejects_db(status="PENDING")
        self.rejects_db(provider_reference="")
        self.create(status="PENDING", provider_reference="provider-order-1")

    def test_cross_provider_exclusion(self):
        self.create()
        self.rejects_db(provider="MERCADO_PAGO", currency="CLP", amount_minor=1190)

    def test_review_blocks_retry(self):
        self.create(status="REVIEW_REQUIRED")
        self.rejects_db()

    def test_cancelled_permits_new_attempt(self):
        first = self.create(status="CANCELLED")
        second = self.create()
        self.assertNotEqual(first.public_id, second.public_id)

    def test_reference_unique_in_origin(self):
        self.create(provider_reference="same", status="PENDING")
        other_order = self.new_order(self.other)
        self.rejects_db(order=other_order, provider_reference="same", status="PENDING")
        self.create(order=other_order, provider_reference="same", status="PENDING", environment="LIVE")

    def test_webpay_blocked_open_and_review(self):
        with patch("app.webpay_reconciliation.reconcile_stale_pending_for_user"):
            for state in ("OPEN", "REVIEW_REQUIRED"):
                PaymentOrder.objects.filter(pk=self.order.pk).update(status=state)
                with self.subTest(state=state), self.assertRaisesMessage(PaymentStartBlocked, "otro medio de pago"):
                    create_pending_webpay_order(user=self.buyer, amount=1190, cart_snapshot=self.snapshot)
        self.assertFalse(WebpayTransaction.objects.exists())

    def test_unresolved_webpay_blocks_alternate(self):
        row = WebpayTransaction.objects.create(user=self.buyer, buy_order="ddpb90-conflict", session_id="fixture", amount=1190)
        with transaction.atomic():
            User.objects.select_for_update().get(pk=self.buyer.pk)
            with self.assertRaises(CheckoutConflict):
                require_no_unresolved_webpay(self.buyer.pk)
            require_no_unresolved_webpay(self.other.pk)
            row.status = "AUTHORIZED"
            row.save(update_fields=["status"])
            with self.assertRaises(CheckoutConflict):
                require_no_unresolved_webpay(self.buyer.pk)
            row.fulfilled_at = timezone.now()
            row.save(update_fields=["fulfilled_at"])
            require_no_unresolved_webpay(self.buyer.pk)

    def test_cancelled_webpay_does_not_block(self):
        WebpayTransaction.objects.create(user=self.buyer, buy_order="ddpb90-cancelled", session_id="fixture", amount=1190, status="CANCELLED")
        with transaction.atomic():
            User.objects.select_for_update().get(pk=self.buyer.pk)
            require_no_unresolved_webpay(self.buyer.pk)
