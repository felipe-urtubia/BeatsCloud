import hashlib
import json
from copy import deepcopy
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.utils import timezone
from . import test_paypal_subscription_reports as fixtures
from .models import (PaymentOrder, SubscriptionReport, SubscriptionBreachDecision,
    SubscriptionPenaltyPolicyAcceptance, SubscriptionPenaltyPolicyVersion,
    PayPalSubscriptionBreachObligation, SubscriptionBreachResolution, WebpayTransaction)
from .paypal_subscription_breach_obligations import register_paypal_breach_obligations, register_report_obligations


@override_settings(PAYPAL_SANDBOX_ENABLED=False, PAYPAL_COMMERCIAL_FULFILLMENT_ENABLED=True,
                   PAYPAL_SUBSCRIPTION_ACTIVATION_ENABLED=True)
class PayPalSubscriptionBreachObligationTests(TestCase):
    subscription = fixtures.PayPalSubscriptionReportTests.subscription
    capture = fixtures.PayPalSubscriptionReportTests.capture
    activate = fixtures.PayPalSubscriptionReportTests.activate
    post_report = fixtures.PayPalSubscriptionReportTests.post_report
    create_report = fixtures.PayPalSubscriptionReportTests.create_report
    raw_report = fixtures.PayPalSubscriptionReportTests.raw_report

    def setUp(self):
        fixtures.PayPalSubscriptionReportTests.setUp(self)
        self.staff = User.objects.create_superuser(username="ddpb90-obligation-admin", password=None)

    def policy_order(self, *, tampered=False):
        # Replace only the unstarted fixture order, never mutate its immutable snapshot.
        old = self.order
        PaymentOrder.objects.filter(pk=old.pk).update(status="CANCELLED")
        terms = dict(version="ddpb90-test-policy", text="Politica contractual de prueba verificable.",
                     fine_amount_clp=5000, currency="CLP", refund_percent=100)
        digest = hashlib.sha256(json.dumps(terms, sort_keys=True, ensure_ascii=False,
                         separators=(",", ":")).encode("utf-8")).hexdigest()
        SubscriptionPenaltyPolicyVersion.objects.create(version=terms["version"], digest=digest,
            policy_text=terms["text"], fine_amount_clp=5000)
        acceptance = SubscriptionPenaltyPolicyAcceptance.objects.create(producer=self.producer,
            version=terms["version"], digest=digest, policy_text=terms["text"], fine_amount_clp=5000)
        snapshot = deepcopy(old.subscription_snapshot)
        snapshot["penalty_policy"] = dict(terms, digest=digest, acceptance_id=acceptance.pk,
            producer_id=self.producer.pk, accepted_at=acceptance.accepted_at.isoformat())
        if tampered:
            snapshot["penalty_policy"]["fine_amount_clp"] = 5001
        snapshot["artist_policy_acceptance"] = dict(buyer_id=self.buyer.pk, digest=digest,
            version=terms["version"], accepted_at=timezone.now().isoformat())
        self.order = PaymentOrder.objects.create(buyer=self.buyer, kind="SUBSCRIPTION", currency="CLP",
            subscription=self.plan, amount_clp=old.amount_clp, subscription_snapshot=snapshot,
            status="REVIEW_REQUIRED")
        self.reference = terms["version"] + ":" + digest

    def resolved(self, report):
        report.status = "RESOLVED"
        report.reviewed_by = self.staff
        report.reviewed_at = timezone.now()
        report.resolution = "Incumplimiento confirmado con evidencia contractual."
        report.save(update_fields=["status", "reviewed_by", "reviewed_at", "resolution"])
        SubscriptionBreachDecision.objects.create(report=report, decided_by=self.staff,
            defense_review_note="Descargo evaluado de forma independiente.", defense_present=False)
        return report

    def valid(self):
        self.policy_order()
        return self.resolved(self.create_report())

    def register(self, report, actor=None):
        return register_paypal_breach_obligations(report_id=report.pk, approver_id=(actor or self.staff).pk)

    def test_pending_obligation_preserves_original_amounts_and_is_idempotent(self):
        report = self.valid()
        row, created = self.register(report)
        self.assertTrue(created)
        self.assertEqual((row.fine_amount_clp, row.refund_amount_clp, row.refund_amount_minor), (5000,1190,119))
        self.assertEqual(row.policy_reference, self.reference)
        self.assertEqual(self.register(report), (row, False))
        self.assertFalse(WebpayTransaction.objects.exists())
        self.assertFalse(SubscriptionBreachResolution.objects.exists())
        self.assertTrue(self.artist.sus.filter(pk=self.plan.pk).exists())
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, "FULFILLED")

    def test_requires_explicit_decision(self):
        self.policy_order()
        with self.assertRaises(ValidationError):
            self.register(self.create_report())

    def test_legacy_policy_not_invented(self):
        with self.assertRaises(ValidationError):
            self.register(self.resolved(self.create_report()))

    def test_tampered_policy_rejected(self):
        self.policy_order(tampered=True)
        with self.assertRaises(ValidationError):
            self.register(self.resolved(self.create_report()))

    def test_unauthorized_actor_rejected(self):
        report = self.valid()
        with self.assertRaises(ValidationError):
            self.register(report, self.other)

    def test_database_rejects_wrong_refund(self):
        report = self.valid()
        with self.assertRaises(IntegrityError), transaction.atomic():
            PayPalSubscriptionBreachObligation.objects.create(report=report, order=self.order,
                approved_by=self.staff, policy_reference=self.reference, fine_amount_clp=5000,
                refund_amount_clp=1190, refund_amount_minor=1)

    def test_database_rejects_missing_decision(self):
        self.policy_order()
        report = self.create_report()
        with self.assertRaises(IntegrityError), transaction.atomic():
            PayPalSubscriptionBreachObligation.objects.create(report=report, order=self.order,
                approved_by=self.staff, policy_reference=self.reference, fine_amount_clp=5000,
                refund_amount_clp=1190, refund_amount_minor=119)

    def test_database_prevents_mutation_and_deletion(self):
        row, _ = self.register(self.valid())
        with self.assertRaises(IntegrityError), transaction.atomic():
            PayPalSubscriptionBreachObligation.objects.filter(pk=row.pk).update(fine_amount_clp=1)
        with self.assertRaises(IntegrityError), transaction.atomic():
            PayPalSubscriptionBreachObligation.objects.filter(pk=row.pk).delete()

    def test_second_report_cannot_register_same_order(self):
        report = self.valid()
        self.register(report)
        second = self.resolved(self.raw_report())
        with self.assertRaises(ValidationError):
            self.register(second)
        self.assertEqual(PayPalSubscriptionBreachObligation.objects.count(), 1)

    def test_admin_dispatch_uses_paypal_service(self):
        report = self.valid()
        with self.settings(PAYPAL_COMMERCIAL_FULFILLMENT_ENABLED=False, PAYPAL_SUBSCRIPTION_ACTIVATION_ENABLED=False):
            row, created = register_report_obligations(report_id=report.pk, approver_id=self.staff.pk)
        self.assertTrue(created)
        self.assertIsInstance(row, PayPalSubscriptionBreachObligation)
