from uuid import uuid4

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase

from .models import WebpayTransaction


class WebpayPaymentOriginDatabaseTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(
            username="webpay_origin_db_test"
        )

    def create_payment(self, **kwargs):
        return WebpayTransaction.objects.create(
            user=self.user,
            buy_order=uuid4().hex,
            session_id=uuid4().hex,
            amount=1000,
            **kwargs,
        )

    def assert_rejected(self, **kwargs):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                self.create_payment(**kwargs)

    def test_unknown_default(self):
        payment = self.create_payment()
        payment.refresh_from_db()

        self.assertEqual(payment.payment_environment, "UNKNOWN")
        self.assertEqual(payment.payment_merchant_fingerprint, "")

    def test_valid_test_and_live(self):
        for mode in ("TEST", "LIVE"):
            with self.subTest(mode=mode):
                payment = self.create_payment(
                    payment_environment=mode,
                    payment_merchant_fingerprint="a" * 64,
                )
                payment.refresh_from_db()

                self.assertEqual(payment.payment_environment, mode)
                self.assertEqual(
                    payment.payment_merchant_fingerprint,
                    "a" * 64,
                )

    def test_invalid_environment(self):
        self.assert_rejected(
            payment_environment="INVALID",
            payment_merchant_fingerprint="a" * 64,
        )

    def test_unknown_with_fingerprint(self):
        self.assert_rejected(
            payment_environment="UNKNOWN",
            payment_merchant_fingerprint="a" * 64,
        )

    def test_test_without_fingerprint(self):
        self.assert_rejected(
            payment_environment="TEST",
            payment_merchant_fingerprint="",
        )

    def test_live_with_uppercase_fingerprint(self):
        self.assert_rejected(
            payment_environment="LIVE",
            payment_merchant_fingerprint="A" * 64,
        )

    def test_live_with_invalid_fingerprint(self):
        for fingerprint in ("z" * 64, "a" * 63):
            with self.subTest(fingerprint=fingerprint):
                self.assert_rejected(
                    payment_environment="LIVE",
                    payment_merchant_fingerprint=fingerprint,
                )

    def test_invalid_direct_update(self):
        payment = self.create_payment()

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                WebpayTransaction.objects.filter(
                    pk=payment.pk
                ).update(payment_environment="LIVE")

        payment.refresh_from_db()
        self.assertEqual(payment.payment_environment, "UNKNOWN")
