from datetime import timedelta

from django.contrib.auth.models import User
from django.db import IntegrityError, connection, transaction
from django.test import TestCase, override_settings
from django.utils import timezone

from .models import PaymentAttempt, PaymentOrder, Usuario
from .paypal_sandbox_completion import complete_sandbox_order


@override_settings(DEBUG=True, PAYPAL_SANDBOX_ENABLED=True)
class SandboxEvidenceIntegrityTests(TestCase):

    def setUp(self):

        self.buyer = User.objects.create_user(
            username="ddpb90-evidence-buyer"
        )

        Usuario.objects.create(
            user=self.buyer,
            tipo_usu=Usuario.ARTISTA,
        )

        self.other = User.objects.create_user(
            username="ddpb90-evidence-other"
        )

        Usuario.objects.create(
            user=self.other,
            tipo_usu=Usuario.ARTISTA,
        )

        self.order = self.make_order(self.buyer)
        self.other_order = self.make_order(self.other)

        self._attempt = None

        self.other_attempt = self.make_attempt(
            self.other_order, "FOREIGN"
        )

    def make_order(self, buyer):
        return PaymentOrder.objects.create(
            buyer=buyer,
            kind="CART",
            amount_clp=1190,
            currency="CLP",
            status="REVIEW_REQUIRED",
            cart_snapshot=[{
                "venta_id": 1,
                "track_id": 1,
                "precio": 1000,
                "iva": 190,
            }],
        )

    def make_attempt(self, order, suffix, *, status="CAPTURED", environment="TEST"):
        return PaymentAttempt.objects.create(
            order=order,
            provider="PAYPAL",
            environment=environment,
            merchant_fingerprint="a" * 64,
            currency="USD",
            amount_minor=119,
            provider_reference="ORDER" + suffix,
            capture_reference=(
                "CAPTURE" + suffix
                if status == "CAPTURED" else None
            ),
            capture_verified_at=(
                timezone.now()
                if status == "CAPTURED" else None
            ),
            status=status,
        )

    def close(self):
        return complete_sandbox_order(
            buyer_id=self.buyer.pk,
            attempt_id=self.attempt.public_id,
        )

    def direct_close(self, attempt, completed_at=None):
        return PaymentOrder.objects.filter(
            pk=self.order.pk
        ).update(
            status="TEST_COMPLETED",
            sandbox_completed_attempt_id=attempt.pk,
            sandbox_completed_at=(
                completed_at
                if completed_at is not None
                else timezone.now()
            ),
        )

    def assert_open_for_review(self):
        self.order.refresh_from_db()
        self.assertEqual(
            self.order.status, "REVIEW_REQUIRED"
        )
        self.assertIsNone(
            self.order.sandbox_completed_attempt_id
        )

    def test_valid_completion_and_idempotency(self):
        first = self.close()
        second = self.close()

        self.assertEqual(first, second)
        self.assertFalse(first["fulfilled"])
        self.assertEqual(
            first["status"], "TEST_COMPLETED"
        )

    def test_foreign_capture_rejected_by_database(self):

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                self.direct_close(self.other_attempt)

        self.assert_open_for_review()

    def test_pending_capture_rejected_by_database(self):
        self._attempt = self.make_attempt(
            self.order, "PRIMARY", status="PENDING"
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                self.direct_close(self.attempt)

        self.assert_open_for_review()

    def test_live_capture_rejected_by_database(self):
        self._attempt = self.make_attempt(
            self.order, "PRIMARY", environment="LIVE"
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                self.direct_close(self.attempt)

        self.assert_open_for_review()

    def test_invalid_completion_timestamp_rejected(self):

        for invalid_time in (
            self.order.created_at - timedelta(seconds=1),
            timezone.now() + timedelta(days=1),
        ):
            with self.subTest(timestamp=invalid_time):
                with self.assertRaises(IntegrityError):
                    with transaction.atomic():
                        self.direct_close(
                            self.attempt, invalid_time
                        )

        self.assert_open_for_review()

    def test_completed_order_is_immutable(self):

        self.close()

        changes = (
            {"amount_clp": 9999},
            {"buyer_id": self.other.pk},
            {"sandbox_completed_attempt_id": self.other_attempt.pk},
            {"status": "OPEN",
             "sandbox_completed_at": None,
             "sandbox_completed_attempt_id": None},
        )

        for update in changes:

            with self.subTest(update=update):
                with self.assertRaises(IntegrityError):
                    with transaction.atomic():
                        PaymentOrder.objects.filter(
                            pk=self.order.pk
                        ).update(**update)

        self.order.refresh_from_db()

        self.assertEqual(
            self.order.status, "TEST_COMPLETED"
        )
        self.assertEqual(self.order.amount_clp, 1190)

    def test_completed_capture_is_immutable(self):

        self.close()

        changes = (
            {"capture_reference": "CHANGEDCAPTURE"},
            {"provider_reference": "CHANGEDORDER"},
            {"merchant_fingerprint": "b" * 64},
            {"amount_minor": 9999},
            {"environment": "LIVE"},
            {"status": "PENDING",
             "capture_reference": None,
             "capture_verified_at": None},
        )

        for update in changes:

            with self.subTest(update=update):
                with self.assertRaises(IntegrityError):
                    with transaction.atomic():
                        PaymentAttempt.objects.filter(
                            pk=self.attempt.pk
                        ).update(**update)

        self.attempt.refresh_from_db()

        self.assertEqual(
            self.attempt.capture_reference, "CAPTUREPRIMARY"
        )
        self.assertEqual(self.attempt.amount_minor, 119)

    def test_completed_evidence_cannot_be_deleted(self):

        self.close()

        statements = (
            (
                "DELETE FROM app_paymentorder WHERE id = %s",
                self.order.pk,
            ),
            (
                "DELETE FROM app_paymentattempt WHERE id = %s",
                self.attempt.pk,
            ),
        )

        for sql, row_id in statements:

            with self.subTest(statement=sql):
                with self.assertRaises(IntegrityError):
                    with transaction.atomic():
                        with connection.cursor() as cursor:
                            cursor.execute(sql, [row_id])

        self.assertTrue(
            PaymentOrder.objects.filter(
                pk=self.order.pk
            ).exists()
        )

        self.assertTrue(
            PaymentAttempt.objects.filter(
                pk=self.attempt.pk
            ).exists()
        )


    @property
    def attempt(self):
        if self._attempt is None:
            self._attempt = self.make_attempt(
                self.order, "PRIMARY"
            )
        return self._attempt

    def test_original_order_terms_immutable_before_capture(self):

        for changes in (
            {"amount_clp": 9999},
            {"buyer_id": self.other.pk},
            {"cart_snapshot": [{
                "venta_id": 2,
                "track_id": 2,
                "precio": 1000,
                "iva": 190,
            }]},
        ):
            with self.subTest(changes=changes):
                with self.assertRaises(IntegrityError):
                    with transaction.atomic():
                        PaymentOrder.objects.filter(
                            pk=self.order.pk
                        ).update(**changes)

        self.order.refresh_from_db()
        self.assertEqual(self.order.amount_clp, 1190)

    def test_attempt_identity_immutable_before_capture(self):

        attempt = self.make_attempt(
            self.order, "PENDING", status="PENDING"
        )

        for changes in (
            {"environment": "LIVE"},
            {"amount_minor": 9999},
            {"merchant_fingerprint": "b" * 64},
        ):
            with self.subTest(changes=changes):
                with self.assertRaises(IntegrityError):
                    with transaction.atomic():
                        PaymentAttempt.objects.filter(
                            pk=attempt.pk
                        ).update(**changes)

    def test_provider_reference_cannot_be_replaced(self):

        attempt = self.make_attempt(
            self.order, "PENDING", status="PENDING"
        )

        for reference in ("CHANGEDORDER", None):
            with self.assertRaises(IntegrityError):
                with transaction.atomic():
                    PaymentAttempt.objects.filter(
                        pk=attempt.pk
                    ).update(provider_reference=reference)

    def test_verified_capture_protected_before_completion(self):

        attempt = self.attempt

        for changes in (
            {"capture_reference": "CHANGEDCAPTURE"},
            {
                "status": "PENDING",
                "capture_reference": None,
                "capture_verified_at": None,
            },
        ):
            with self.assertRaises(IntegrityError):
                with transaction.atomic():
                    PaymentAttempt.objects.filter(
                        pk=attempt.pk
                    ).update(**changes)

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                with connection.cursor() as cursor:
                    cursor.execute(
                        "DELETE FROM app_paymentattempt WHERE id = %s",
                        [attempt.pk],
                    )

        self.assert_open_for_review()

    def test_valid_capture_transition_remains_allowed(self):

        attempt = PaymentAttempt.objects.create(
            order=self.order,
            provider="PAYPAL",
            environment="TEST",
            merchant_fingerprint="a" * 64,
            currency="USD",
            amount_minor=119,
            status="STARTING",
        )

        attempt.provider_reference = "NEWVERIFIEDORDER"
        attempt.status = "PENDING"
        attempt.save(update_fields=[
            "provider_reference", "status",
        ])

        attempt.status = "REVIEW_REQUIRED"
        attempt.save(update_fields=["status"])

        attempt.status = "CAPTURED"
        attempt.capture_reference = "NEWVERIFIEDCAPTURE"
        attempt.capture_verified_at = timezone.now()
        attempt.save(update_fields=[
            "status",
            "capture_reference",
            "capture_verified_at",
        ])

        self._attempt = attempt

        self.assertEqual(
            self.close()["status"], "TEST_COMPLETED"
        )
