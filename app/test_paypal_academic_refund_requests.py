"""Pending TEST-only refund registration; no provider calls."""
from unittest.mock import patch
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from . import test_paypal_academic_reports as fixtures
from . import test_paypal_academic_report_moderation as moderation
from .models import (AcademicSubscriptionRefundRequest, SubscriptionReport, PayPalSubscriptionBreachObligation,
    SubscriptionBreachResolution, PaymentOrder, WebpayTransaction)
from .paypal_academic_refund_requests import register_academic_refund_request


@override_settings(SECURE_SSL_REDIRECT=False)
class AcademicRefundRequestTests(TestCase):
    post = fixtures.AcademicSubscriptionReportTests.post
    submit = moderation.AcademicReportModerationTests.submit
    start = moderation.AcademicReportModerationTests.start
    defense = moderation.AcademicReportModerationTests.defense
    assert_status = moderation.AcademicReportModerationTests.assert_status

    def setUp(self):
        moderation.AcademicReportModerationTests.setUp(self)

    def resolve(self):
        self.start()
        self.assertEqual(self.defense(self.seller).status_code, 201)
        self.client.force_login(self.admin)
        self.assertEqual(self.submit("RESOLVED", self.resolution, confirm_breach="on", defense_review_note=self.note).status_code, 302)
        self.assert_status("RESOLVED")

    def register(self, enabled=True, actor=None):
        with patch("app.paypal_academic_refund_requests.academic_runtime_ready", return_value=enabled):
            return register_academic_refund_request(report_id=self.report.pk, approver_id=(actor or self.admin).pk)

    def raw(self, **changes):
        data = dict(report=self.report, order=self.order, approved_by=self.admin, amount_clp=5000, amount_minor=500)
        data.update(changes)
        return AcademicSubscriptionRefundRequest.objects.create(**data)

    def test_register_idempotent_exact_amount_and_no_money(self):
        self.resolve()
        request, created = self.register()
        self.assertTrue(created)
        self.assertEqual((request.amount_clp, request.amount_minor), (5000,500))
        again, created = self.register()
        self.assertFalse(created)
        self.assertEqual(again.pk, request.pk)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, "TEST_COMPLETED")
        self.assertFalse(PayPalSubscriptionBreachObligation.objects.exists())
        self.assertFalse(SubscriptionBreachResolution.objects.exists())
        self.assertFalse(WebpayTransaction.objects.exists())

    def test_open_and_review_rejected(self):
        with self.assertRaises(ValidationError): self.register()
        self.start()
        with self.assertRaises(ValidationError): self.register()
        self.assertFalse(AcademicSubscriptionRefundRequest.objects.exists())

    def test_resolved_without_explicit_decision_rejected(self):
        self.start()
        self.assertEqual(self.submit("RESOLVED", self.resolution).status_code,302)
        with self.assertRaises(ValidationError): self.register()
        self.assertFalse(AcademicSubscriptionRefundRequest.objects.exists())

    def test_runtime_and_actor_rejected(self):
        self.resolve()
        with self.assertRaises(ValidationError): self.register(enabled=False)
        with self.assertRaises(ValidationError): self.register(actor=self.other)
        self.buyer.is_superuser=True; self.buyer.is_staff=True
        self.buyer.save(update_fields=["is_superuser","is_staff"])
        with self.assertRaises(ValidationError): self.register(actor=self.buyer)
        self.assertFalse(AcademicSubscriptionRefundRequest.objects.exists())

    def test_database_rejects_open_report_and_wrong_amount(self):
        with self.assertRaises(IntegrityError), transaction.atomic(): self.raw()
        self.resolve()
        with self.assertRaises(IntegrityError), transaction.atomic(): self.raw(amount_minor=499)
        with self.assertRaises(IntegrityError), transaction.atomic(): self.raw(approved_by=self.other)
        self.assertFalse(AcademicSubscriptionRefundRequest.objects.exists())
        self.assertTrue(self.register()[1])

    def test_database_immutable_and_unique(self):
        self.resolve()
        row,_=self.register()
        with self.assertRaises(IntegrityError), transaction.atomic(): self.raw()
        with self.assertRaises(IntegrityError), transaction.atomic(): AcademicSubscriptionRefundRequest.objects.filter(pk=row.pk).update(amount_clp=1)
        with self.assertRaises(IntegrityError), transaction.atomic(): AcademicSubscriptionRefundRequest.objects.filter(pk=row.pk).delete()
        self.assertEqual(AcademicSubscriptionRefundRequest.objects.count(),1)
