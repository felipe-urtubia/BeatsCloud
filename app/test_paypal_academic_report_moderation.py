"""Academic reporting moderation via real Django HTTP views; no provider calls."""
import json
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings
from django.urls import reverse
from . import test_paypal_academic_reports as fixtures
from .models import (SubscriptionReport, SubscriptionReportDefense, SubscriptionBreachDecision,
                     PayPalSubscriptionBreachObligation, SubscriptionBreachResolution, Usuario)
from .subscription_defenses_api import subscription_defenses_api
from .subscription_reports_api import subscription_reports_api
from .paypal_subscription_breach_obligations import register_report_obligations


@override_settings(SECURE_SSL_REDIRECT=False)
class AcademicReportModerationTests(TestCase):
    post = fixtures.AcademicSubscriptionReportTests.post

    def setUp(self):
        fixtures.AcademicSubscriptionReportTests.setUp(self)
        response = self.post()
        self.assertEqual(response.status_code, 201, response.content)
        self.report = SubscriptionReport.objects.get()
        self.change_url = reverse("admin:app_subscriptionreport_change", args=[self.report.pk])
        self.defenses = reverse(subscription_defenses_api)
        self.reports = reverse(subscription_reports_api)
        self.resolution = "Resolucion academica: beneficios revisados en entorno de prueba."
        self.note = "Descargo y oportunidad de respuesta revisados en entorno de prueba."
        self.client.force_login(self.admin)

    def submit(self, status, resolution="", **extra):
        data = {"status": status, "resolution": resolution, "_save": "Save", **extra}
        return self.client.post(self.change_url, data)

    def assert_status(self, status):
        self.report.refresh_from_db()
        self.assertEqual(self.report.status, status)
        self.assertEqual(self.report.payment_order_id, self.order.pk)
        self.assertIsNone(self.report.payment_id)

    def start(self):
        self.assertEqual(self.submit("IN_REVIEW").status_code, 302)
        self.assert_status("IN_REVIEW")
        self.assertEqual(self.report.reviewed_by_id, self.admin.pk)

    def defense(self, user):
        self.client.force_login(user)
        return self.client.post(self.defenses, {"report_id": self.report.pk,
            "description": "Descargo academico sobre los beneficios de la membresia."},
            content_type="application/json", HTTP_X_REPORT_OWNER=str(user.pk))

    def test_admin_identifies_test_origin_and_hides_capture(self):
        response = self.client.get(self.change_url)
        self.assertContains(response, "PayPal Sandbox TEST")
        self.assertContains(response, "Sin validez comercial")
        self.assertContains(response, "Plan TEST")
        self.assertNotContains(response, self.attempt.capture_reference)
        self.assertNotContains(response, self.attempt.provider_reference)

    def test_full_moderation_with_defense_and_no_commercial_obligation(self):
        self.start()
        self.assertEqual(self.defense(self.seller).status_code, 201)
        self.assertEqual(self.defense(self.seller).status_code, 409)
        self.client.force_login(self.admin)
        response = self.submit("RESOLVED", self.resolution, confirm_breach="on", defense_review_note=self.note)
        self.assertEqual(response.status_code, 302)
        self.assert_status("RESOLVED")
        decision = SubscriptionBreachDecision.objects.get(report=self.report)
        self.assertTrue(decision.defense_present)
        self.assertEqual(decision.decided_by_id, self.admin.pk)
        self.assertEqual(decision.defense_review_note, self.note)
        with self.assertRaises(ValidationError):
            register_report_obligations(report_id=self.report.pk, approver_id=self.admin.pk)
        self.assertFalse(PayPalSubscriptionBreachObligation.objects.exists())
        self.assertFalse(SubscriptionBreachResolution.objects.exists())
        self.client.force_login(self.buyer)
        result = self.client.get(self.reports, HTTP_X_REPORT_OWNER=str(self.buyer.pk))
        self.assertEqual(result.status_code, 200)
        row = result.json()["reports"][0]
        self.assertEqual(row["resolution"], self.resolution)
        self.assertEqual(row["contract_started_at"], self.order.sandbox_completed_at.isoformat())
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, "TEST_COMPLETED")
        self.assertIsNone(self.order.commercial_fulfilled_at)

    def test_no_defense_until_review(self):
        self.assertEqual(self.defense(self.seller).status_code, 409)
        self.assertFalse(SubscriptionReportDefense.objects.exists())
        self.assert_status("OPEN")

    def test_other_producer_cannot_read_or_defend(self):
        self.start()
        other = get_user_model().objects.create_user(username="g3b_unrelated_producer")
        Usuario.objects.create(user=other, tipo_usu=Usuario.PRODUCTOR)
        self.assertEqual(self.defense(other).status_code, 404)
        result = self.client.get(self.defenses, HTTP_X_REPORT_OWNER=str(other.pk))
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json()["reports"], [])
        self.assertFalse(SubscriptionReportDefense.objects.exists())

    def test_cannot_skip_review_or_confirm_without_note(self):
        self.assertEqual(self.submit("RESOLVED", self.resolution).status_code, 200)
        self.assert_status("OPEN")
        self.start()
        self.assertEqual(self.submit("RESOLVED", self.resolution, confirm_breach="on").status_code, 200)
        self.assert_status("IN_REVIEW")
        self.assertFalse(SubscriptionBreachDecision.objects.exists())

    def test_dismissal_cannot_be_reopened(self):
        self.start()
        self.assertEqual(self.submit("DISMISSED", self.resolution).status_code, 302)
        self.assert_status("DISMISSED")
        self.assertEqual(self.submit("OPEN").status_code, 403)
        self.assert_status("DISMISSED")
        self.assertFalse(SubscriptionBreachDecision.objects.exists())
        self.assertFalse(PayPalSubscriptionBreachObligation.objects.exists())

    def test_conflicted_superuser_cannot_moderate(self):
        self.seller.is_staff = self.seller.is_superuser = True
        self.seller.save(update_fields=["is_staff", "is_superuser"])
        self.client.force_login(self.seller)
        self.assertIn(self.submit("IN_REVIEW").status_code, (302,403,404))
        self.assert_status("OPEN")
