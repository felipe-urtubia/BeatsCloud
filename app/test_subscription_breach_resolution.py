"""Pruebas del modelo economico de incumplimiento."""

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models.deletion import ProtectedError
from django.test import TestCase
from django.utils import timezone

from .models import (
    SubscriptionBreachResolution,
    SubscriptionReport,
    Suscripcion,
    Usuario,
    WebpayTransaction,
)


class SubscriptionBreachResolutionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin_user = User.objects.create_superuser(
            username="breach_admin", email="admin@example.com",
        )
        cls.artist_user = User.objects.create_user(username="breach_artist")
        cls.artist = Usuario.objects.create(
            user=cls.artist_user, tipo_usu=Usuario.ARTISTA,
        )
        cls.producer = Usuario.objects.create(
            user=User.objects.create_user(username="breach_producer"),
            tipo_usu=Usuario.PRODUCTOR,
        )
        cls.plan = Suscripcion.objects.create(
            detalle="Plan de prueba", precio=15000, user=cls.producer,
        )
        cls.payment = cls.make_payment("breach-order-1")
        cls.report = cls.make_report(cls.payment)

    @classmethod
    def make_payment(cls, order):
        return WebpayTransaction.objects.create(
            user=cls.artist_user, suscripcion=cls.plan,
            buy_order=order, session_id=order + "-session",
            amount=15000, status=WebpayTransaction.ESTADO_AUTORIZADO,
            fulfilled_at=timezone.now(),
            suscripcion_snapshot={"detalle": "Plan de prueba", "precio": 15000},
        )

    @classmethod
    def make_report(cls, payment):
        return SubscriptionReport.objects.create(
            artist=cls.artist, producer=cls.producer,
            subscription=cls.plan, payment=payment,
            reason=SubscriptionReport.Reason.MISSING_BENEFITS,
            description="Descripcion del incumplimiento para pruebas locales.",
            status=SubscriptionReport.Status.RESOLVED,
            resolution="Incumplimiento confirmado en datos sinteticos.",
            reviewed_by=cls.admin_user, reviewed_at=timezone.now(),
        )

    def build(self, **overrides):
        data = dict(
            report=self.report, payment=self.payment,
            approved_by=self.admin_user, policy_reference="TEST-ONLY-v1",
            fine_amount_clp=1000, refund_amount_clp=15000,
        )
        data.update(overrides)
        return SubscriptionBreachResolution(**data)

    def persist(self, **overrides):
        obj = self.build(**overrides)
        obj.full_clean()
        obj.save()
        return obj

    def assert_invalid(self, field, **overrides):
        with self.assertRaises(ValidationError) as raised:
            self.build(**overrides).full_clean()
        self.assertIn(field, raised.exception.message_dict)

    def assert_db_rejects(self, **overrides):
        # Bypass full_clean to exercise actual PostgreSQL constraints.
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.build(**overrides).save(force_insert=True)

    def test_valid_resolution_is_pending(self):
        obj = self.persist()
        obj.refresh_from_db()
        self.assertEqual(obj.fine_status, "PENDING")
        self.assertEqual(obj.refund_status, "PENDING")
        self.assertEqual(obj.refund_amount_clp, 15000)
        self.assertIsNone(obj.fine_confirmed_at)
        self.assertIsNone(obj.refund_confirmed_at)
        self.payment.refresh_from_db()
        self.assertEqual(self.payment.status, "AUTHORIZED")
        self.assertEqual(self.payment.amount, 15000)

    def test_positive_fine_database_constraint(self):
        for amount in (0, -1):
            with self.subTest(amount=amount):
                self.assert_db_rejects(fine_amount_clp=amount)

    def test_positive_refund_database_constraint(self):
        for amount in (0, -1):
            with self.subTest(amount=amount):
                self.assert_db_rejects(refund_amount_clp=amount)

    def test_fine_status_database_constraint(self):
        self.assert_db_rejects(fine_status="INVALID")

    def test_refund_status_database_constraint(self):
        self.assert_db_rejects(refund_status="INVALID")

    def test_fine_confirmation_requires_date_and_reference(self):
        now = timezone.now()
        for values in ({}, {"fine_confirmed_at": now}, {"fine_reference": "TEST-F"}):
            with self.subTest(values=values):
                self.assert_db_rejects(fine_status="CONFIRMED", **values)

    def test_refund_confirmation_requires_date_and_reference(self):
        now = timezone.now()
        for values in ({}, {"refund_confirmed_at": now}, {"refund_reference": "TEST-R"}):
            with self.subTest(values=values):
                self.assert_db_rejects(refund_status="CONFIRMED", **values)

    def test_unconfirmed_fine_cannot_have_confirmation_date(self):
        self.assert_db_rejects(fine_confirmed_at=timezone.now())

    def test_unconfirmed_refund_cannot_have_confirmation_date(self):
        self.assert_db_rejects(refund_confirmed_at=timezone.now())

    def test_confirmation_fields_are_structurally_valid(self):
        # Synthetic references only: not proof of a real payment.
        obj = self.persist(
            fine_status="CONFIRMED", fine_reference="TEST-F",
            fine_confirmed_at=timezone.now(),
            refund_status="CONFIRMED", refund_reference="TEST-R",
            refund_confirmed_at=timezone.now(),
        )
        obj.refresh_from_db()
        self.assertEqual(obj.fine_status, "CONFIRMED")
        self.assertEqual(obj.refund_status, "CONFIRMED")

    def test_duplicate_report_database_constraint(self):
        self.persist()
        other_payment = self.make_payment("breach-order-2")
        self.assert_db_rejects(payment=other_payment)
        self.assertEqual(SubscriptionBreachResolution.objects.count(), 1)

    def test_duplicate_payment_database_constraint(self):
        self.persist()
        other_report = self.make_report(self.payment)
        self.assert_db_rejects(report=other_report)
        self.assertEqual(SubscriptionBreachResolution.objects.count(), 1)

    def test_refund_must_equal_original_amount(self):
        for amount in (14999, 15001):
            with self.subTest(amount=amount):
                self.assert_invalid("refund_amount_clp", refund_amount_clp=amount)

    def test_policy_reference_cannot_be_blank(self):
        for reference in ("", "   "):
            with self.subTest(reference=reference):
                self.assert_invalid("policy_reference", policy_reference=reference)

    def test_payment_must_match_report(self):
        self.assert_invalid("payment", payment=self.make_payment("breach-order-3"))

    def test_payment_must_match_artist(self):
        self.payment.user = self.producer.user
        self.payment.save(update_fields=["user"])
        self.assert_invalid("payment")

    def test_payment_must_match_producer(self):
        other_producer = Usuario.objects.create(
            user=User.objects.create_user(username="breach_other_producer"),
            tipo_usu=Usuario.PRODUCTOR,
        )
        self.report.producer = other_producer
        self.report.save(update_fields=["producer"])
        self.assert_invalid("payment")

    def test_report_must_be_resolved(self):
        for status in ("OPEN", "IN_REVIEW", "DISMISSED"):
            with self.subTest(status=status):
                self.report.status = status
                self.report.save(update_fields=["status"])
                self.assert_invalid("report")

    def test_payment_must_be_authorized(self):
        for status in ("PENDING", "CANCELLED"):
            with self.subTest(status=status):
                self.payment.status = status
                self.payment.save(update_fields=["status"])
                self.assert_invalid("payment")

    def test_unfulfilled_payment_is_rejected(self):
        self.payment.fulfilled_at = None
        self.payment.save(update_fields=["fulfilled_at"])
        self.assert_invalid("payment")

    def test_archived_payment_is_rejected(self):
        self.payment.archived_for_review = True
        self.payment.save(update_fields=["archived_for_review"])
        self.assert_invalid("payment")

    def test_report_payment_and_approver_are_protected(self):
        self.persist()
        for obj in (self.report, self.payment, self.admin_user):
            with self.subTest(model=type(obj).__name__):
                with self.assertRaises(ProtectedError):
                    obj.delete()
        self.assertEqual(SubscriptionBreachResolution.objects.count(), 1)
