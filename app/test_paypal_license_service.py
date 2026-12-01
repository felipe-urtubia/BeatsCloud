"""PayPal license tests using synthetic commercial captures."""

from copy import copy

from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.utils import timezone

from . import test_commercial_payment_history as fixtures
from .models import (
    HistorialCompra,
    Licencia,
    PaymentAttempt,
    PaymentOrder,
    WebpayTransaction,
)
from .license_service import LicenseError, verify_license
from .paypal_license_service import issue_paypal_license


TEST_KEY = "ddpb90-test-license-key-independent-2026"
ROTATED_KEY = "ddpb90-rotated-license-key-independent-2026"


@override_settings(
    LICENSE_SIGNING_KEY=TEST_KEY,
    LICENSE_SIGNING_KEY_FALLBACKS=(),
)
class PayPalLicenseServiceTests(TestCase):

    capture = fixtures.CommercialPaymentHistoryTests.capture
    purchase = fixtures.CommercialPaymentHistoryTests.purchase
    sale = fixtures.CommercialPaymentHistoryTests.sale

    def setUp(self):
        fixtures.CommercialPaymentHistoryTests.setUp(self)

    def commercial_purchase(self):
        attempt = self.capture()
        purchase = self.purchase(attempt)
        self.sale(attempt)
        return purchase, attempt

    def issue(self):
        purchase, attempt = self.commercial_purchase()
        license, created = issue_paypal_license(
            purchase, attempt
        )
        self.assertTrue(created)
        return license, purchase, attempt

    def test_issue_and_idempotent_verification(self):

        license, purchase, attempt = self.issue()

        self.assertIsNone(license.transaccion_id)
        self.assertEqual(
            license.payment_attempt_id, attempt.pk
        )
        self.assertEqual(
            license.buy_order,
            "PP-" + str(self.order.public_id),
        )
        self.assertEqual(
            len(license.verification_hash), 64
        )
        self.assertTrue(verify_license(license))

        again, created = issue_paypal_license(
            purchase, attempt
        )

        self.assertFalse(created)
        self.assertEqual(again.pk, license.pk)
        self.assertEqual(Licencia.objects.count(), 1)
        self.assertFalse(WebpayTransaction.objects.exists())

    def test_key_rotation_preserves_previous_license(self):

        license, _, _ = self.issue()

        with self.settings(
            LICENSE_SIGNING_KEY=ROTATED_KEY,
            LICENSE_SIGNING_KEY_FALLBACKS=(TEST_KEY,),
        ):
            self.assertTrue(verify_license(license))

        with self.settings(
            LICENSE_SIGNING_KEY=ROTATED_KEY,
            LICENSE_SIGNING_KEY_FALLBACKS=(),
        ):
            self.assertFalse(verify_license(license))

    def test_tampered_signature_or_code_rejected(self):

        license, _, _ = self.issue()

        for field, value in (
            ("verification_hash", "0" * 64),
            ("license_code", "BC-ALTERED"),
            ("buy_order", "PP-WRONG"),
        ):
            altered = copy(license)
            setattr(altered, field, value)
            self.assertFalse(verify_license(altered))

    def test_sandbox_capture_cannot_issue_license(self):

        attempt = self.capture("TEST")

        purchase = HistorialCompra.objects.create(
            usuario=self.artist,
            track=self.track,
            origen_adquisicion="free",
        )

        with self.assertRaises(LicenseError):
            issue_paypal_license(purchase, attempt)

        self.assertFalse(Licencia.objects.exists())

    def test_foreign_attempt_rejected(self):

        purchase, attempt = self.commercial_purchase()

        other_order = PaymentOrder.objects.create(
            buyer=self.other,
            kind="CART",
            amount_clp=1190,
            currency="CLP",
            cart_snapshot=self.order.cart_snapshot,
            status="REVIEW_REQUIRED",
        )

        other_attempt = PaymentAttempt.objects.create(
            order=other_order,
            provider="PAYPAL",
            environment="LIVE",
            currency="USD",
            amount_minor=119,
            merchant_fingerprint="a" * 64,
            provider_reference="FOREIGNLICENSEORDER",
            capture_reference="FOREIGNLICENSECAPTURE",
            capture_verified_at=timezone.now(),
            status="CAPTURED",
        )

        with self.assertRaises(LicenseError):
            issue_paypal_license(
                purchase, other_attempt
            )

        self.assertFalse(Licencia.objects.exists())

    def test_missing_sale_prevents_issuance(self):

        attempt = self.capture()
        purchase = self.purchase(attempt)

        with self.assertRaises(LicenseError):
            issue_paypal_license(purchase, attempt)

        self.assertFalse(Licencia.objects.exists())

    def test_database_rejects_two_payment_origins(self):

        purchase, attempt = self.commercial_purchase()

        webpay = WebpayTransaction.objects.create(
            user=self.buyer,
            buy_order="ddpb90-license-fixture-wp",
            session_id="fixture",
            amount=1190,
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Licencia.objects.create(
                    compra=purchase,
                    transaccion=webpay,
                    payment_attempt=attempt,
                    buy_order="PP-" + str(self.order.public_id),
                    license_code="BC-FIXTURE-DOUBLE",
                    verification_hash="b" * 64,
                )

    def test_database_rejects_unrelated_purchase(self):

        attempt = self.capture()

        purchase = HistorialCompra.objects.create(
            usuario=self.artist,
            track=self.track,
            origen_adquisicion="free",
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Licencia.objects.create(
                    compra=purchase,
                    payment_attempt=attempt,
                    buy_order="PP-" + str(self.order.public_id),
                    license_code="BC-FIXTURE-INVALID",
                    verification_hash="c" * 64,
                )

    def test_paypal_license_cannot_be_modified_or_deleted(self):

        license, _, _ = self.issue()

        for changes in (
            {"verification_hash": "f" * 64},
            {"buy_order": "PP-ALTERED"},
            {"license_code": "BC-ALTERED"},
        ):
            with self.assertRaises(IntegrityError):
                with transaction.atomic():
                    Licencia.objects.filter(
                        pk=license.pk
                    ).update(**changes)

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Licencia.objects.filter(
                    pk=license.pk
                ).delete()

        license.refresh_from_db()
        self.assertTrue(verify_license(license))
