"""DB regression of academic reporting; no provider calls."""
import json
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase, RequestFactory, override_settings
from django.db import IntegrityError, transaction
from django.utils import timezone
from app.models import (Usuario, Suscripcion, PaymentOrder, PaymentAttempt,
    SubscriptionReport, SubscriptionBreachDecision, PayPalSubscriptionBreachObligation,
    WebpayTransaction)
from app.subscription_reports_api import subscription_reports_api
from app.paypal_sandbox_completion import complete_sandbox_order
from app.paypal_academic_evidence import verified_test_evidence
from app.paypal_subscription_breach_obligations import register_report_obligations


class AcademicSubscriptionReportTests(TestCase):
    def setUp(self):
        U = get_user_model()
        self.buyer = U.objects.create_user(username="g3b_artist")
        self.other = U.objects.create_user(username="g3b_other")
        self.seller = U.objects.create_user(username="g3b_seller")
        self.admin = U.objects.create_superuser(username="g3b_admin", email="g3b@invalid.example", password="LocalFixtureOnly2026!")
        self.artist = Usuario.objects.create(user=self.buyer, tipo_usu=Usuario.ARTISTA)
        Usuario.objects.create(user=self.other, tipo_usu=Usuario.ARTISTA)
        self.producer = Usuario.objects.create(user=self.seller, tipo_usu=Usuario.PRODUCTOR)
        self.plan = Suscripcion.objects.create(user=self.producer, detalle="Plan TEST", precio=5000,
            descripcion="Prueba", beneficios=["Contenido"], duracion_cantidad=1, duracion_unidad="meses")
        self.snapshot = dict(detalle="Plan TEST", descripcion="Prueba", beneficios=["Contenido"],
            precio=5000, duracion_cantidad=1, duracion_unidad="meses")
        self.order = PaymentOrder.objects.create(buyer=self.buyer, kind="SUBSCRIPTION", amount_clp=5000,
            subscription=self.plan, subscription_snapshot=self.snapshot)
        now = timezone.now()
        self.attempt = PaymentAttempt.objects.create(order=self.order, provider="PAYPAL", environment="TEST",
            merchant_fingerprint="a"*64, currency="USD", amount_minor=500, exchange_rate_clp_per_usd=Decimal("1000"),
            provider_reference="TEST-ORDER", capture_reference="TEST-CAPTURE", capture_verified_at=now, status="CAPTURED")
        self.order.status="REVIEW_REQUIRED"
        self.order.save(update_fields=["status"])
        # Use the existing local completion service; no provider calls.
        with override_settings(DEBUG=True, PAYPAL_SANDBOX_ENABLED=True, BEATSCLOUD_ACADEMIC_SANDBOX=False):
            complete_sandbox_order(buyer_id=self.buyer.pk, attempt_id=self.attempt.public_id)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status,"TEST_COMPLETED")
        self.assertIsNone(self.order.commercial_fulfilled_at)
        verified_test_evidence(self.order, owner_id=self.buyer.pk, now=timezone.now())
        self.factory=RequestFactory()

    def post(self, user=None, enabled=True, owner=None):
        user=user or self.buyer
        req=self.factory.post("/api/subscription-reports/", json.dumps(dict(subscription_id=self.plan.pk,
            reason="MISSING_BENEFITS", description="Reporte academico ficticio de prueba.")),
            content_type="application/json", HTTP_X_REPORT_OWNER=str(owner if owner is not None else user.pk))
        req.user=user
        req._dont_enforce_csrf_checks=True
        with patch("app.paypal_academic_report_origin.academic_runtime_ready", return_value=enabled):
            return subscription_reports_api(req)

    def test_exact_academic_origin_and_duplicate(self):
        response=self.post()
        self.assertEqual(response.status_code,201,response.content)
        report=SubscriptionReport.objects.get()
        self.assertEqual(report.payment_order_id,self.order.pk)
        self.assertIsNone(report.payment_id)
        self.assertEqual(json.loads(response.content)["report"]["contract_started_at"], self.order.sandbox_completed_at.isoformat())
        self.assertEqual(self.post().status_code,409)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status,"TEST_COMPLETED")
        self.assertIsNone(self.order.commercial_fulfilled_at)

    def test_other_buyer_and_changed_owner(self):
        self.assertEqual(self.post(user=self.other).status_code,404)
        self.assertEqual(self.post(owner=self.other.pk).status_code,409)
        self.assertFalse(SubscriptionReport.objects.exists())

    def test_disabled_academic_runtime(self):
        self.assertEqual(self.post(enabled=False).status_code,404)
        self.assertFalse(SubscriptionReport.objects.exists())

    def reject_invalid_evidence(self, field, value):
        # Completed captures are immutable. Assert the database guard first.
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                PaymentAttempt.objects.filter(pk=self.attempt.pk).update(**{field:value})
        self.attempt.refresh_from_db()
        self.assertNotEqual(getattr(self.attempt,field),value)
        # Exercise the actual evidence validator against invalid in-memory input,
        # without bypassing database protections or altering the persisted capture.
        def invalid(order, *, owner_id, now):
            setattr(order.sandbox_completed_attempt,field,value)
            return verified_test_evidence(order,owner_id=owner_id,now=now)
        with patch("app.paypal_academic_report_origin.verified_test_evidence",side_effect=invalid):
            self.assertEqual(self.post().status_code,404)
        self.assertFalse(SubscriptionReport.objects.exists())
        self.assertEqual(self.post().status_code,201)

    def test_inconsistent_capture_amount(self):
        self.reject_invalid_evidence("amount_minor",499)

    def test_live_capture_cannot_be_academic(self):
        self.reject_invalid_evidence("environment","LIVE")

    def test_newer_webpay_preserved(self):
        payment=WebpayTransaction.objects.create(user=self.buyer, buy_order="g3b-webpay", session_id="g3b-session",
            amount=5000, suscripcion=self.plan, suscripcion_snapshot=self.snapshot, status="AUTHORIZED",
            fulfilled_at=timezone.now(), suscripcion_duracion_cantidad=1, suscripcion_duracion_unidad="meses")
        self.assertEqual(self.post().status_code,201)
        self.assertEqual(SubscriptionReport.objects.get().payment_id,payment.pk)

    def test_resolved_test_report_cannot_create_commercial_obligation(self):
        self.assertEqual(self.post().status_code,201)
        report=SubscriptionReport.objects.get()
        report.status="RESOLVED"
        report.resolution="Resolucion academica ficticia y documentada."
        report.reviewed_by=self.admin
        report.reviewed_at=timezone.now()
        report.save()
        SubscriptionBreachDecision.objects.create(report=report, decided_by=self.admin,
            defense_review_note="Descargos revisados en entorno de prueba.", defense_present=False)
        with self.assertRaises(ValidationError):
            register_report_obligations(report_id=report.pk, approver_id=self.admin.pk)
        self.assertFalse(PayPalSubscriptionBreachObligation.objects.exists())
        # The unchanged database economic guard must also reject direct insertion.
        with self.assertRaises(IntegrityError), transaction.atomic():
            PayPalSubscriptionBreachObligation.objects.create(report=report, order=self.order,
                approved_by=self.admin, policy_reference="fixture", fine_amount_clp=100,
                refund_amount_clp=5000, refund_amount_minor=500)
        self.assertFalse(PayPalSubscriptionBreachObligation.objects.exists())
        self.order.refresh_from_db()
        self.assertEqual(self.order.status,"TEST_COMPLETED")

    def raw_report(self, **changes):
        values = dict(artist=self.artist, producer=self.producer, subscription=self.plan,
            payment_order=self.order, reason="OTHER", description="Reporte academico directo de prueba.")
        values.update(changes)
        return SubscriptionReport.objects.create(**values)

    def test_database_rejects_academic_report_wrong_buyer(self):
        other=Usuario.objects.get(user=self.other)
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.raw_report(artist=other)
        self.assertFalse(SubscriptionReport.objects.exists())

    def test_database_rejects_academic_report_wrong_plan(self):
        other_plan=Suscripcion.objects.create(user=self.producer, detalle="Otro plan", precio=5000)
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.raw_report(subscription=other_plan)
        self.assertFalse(SubscriptionReport.objects.exists())

    def test_database_rejects_uncompleted_order(self):
        pending=PaymentOrder.objects.create(buyer=self.buyer, kind="SUBSCRIPTION", amount_clp=5000,
            subscription=self.plan, subscription_snapshot=self.snapshot)
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.raw_report(payment_order=pending)
        self.assertFalse(SubscriptionReport.objects.exists())

    def test_database_preserves_academic_report_identity(self):
        self.assertEqual(self.post().status_code,201)
        report=SubscriptionReport.objects.get()
        with self.assertRaises(IntegrityError), transaction.atomic():
            SubscriptionReport.objects.filter(pk=report.pk).update(description="Cambio de identidad no permitido.")
        with self.assertRaises(IntegrityError), transaction.atomic():
            SubscriptionReport.objects.filter(pk=report.pk).delete()
        self.assertTrue(SubscriptionReport.objects.filter(pk=report.pk,payment_order=self.order).exists())
