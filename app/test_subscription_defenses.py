"""Pruebas del acceso y registro de descargos."""
import json
from django.contrib.auth.models import User
from django.db import IntegrityError, transaction
from django.db.models.deletion import ProtectedError
from django.test import TestCase, Client, override_settings
from django.urls import reverse
from django.utils import timezone
from .models import SubscriptionReport, SubscriptionReportDefense, SubscriptionBreachResolution, Suscripcion, Usuario, WebpayTransaction


@override_settings(SECURE_SSL_REDIRECT=False)
class SubscriptionDefenseTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.artist = Usuario.objects.create(user=User.objects.create_user(username="def_artist"), tipo_usu=Usuario.ARTISTA)
        cls.producer = Usuario.objects.create(user=User.objects.create_user(username="def_producer"), tipo_usu=Usuario.PRODUCTOR)
        cls.other = Usuario.objects.create(user=User.objects.create_user(username="def_other"), tipo_usu=Usuario.PRODUCTOR)
        cls.admin_user = User.objects.create_superuser(username="def_admin", password="test-password")
        cls.plan = Suscripcion.objects.create(user=cls.producer, detalle="Plan", precio=15000)
        cls.payment = WebpayTransaction.objects.create(user=cls.artist.user, suscripcion=cls.plan, buy_order="def-order", session_id="def-private-session", webpay_token="def-private-token", amount=15000, fulfilled_at=timezone.now(), status="AUTHORIZED")
        cls.report = SubscriptionReport.objects.create(artist=cls.artist, producer=cls.producer, subscription=cls.plan, payment=cls.payment, reason="MISSING_BENEFITS", description="Reporte original de prueba para revision", status="IN_REVIEW")

    def setUp(self):
        self.url = reverse("api_subscription_defenses")
        self.client.force_login(self.producer.user)
        self.owner = str(self.producer.user_id)
        self.description = "El servicio se entrego segun las condiciones acordadas."

    def submit(self, **changes):
        data = {"report_id": self.report.pk, "description": self.description}
        data.update(changes)
        return self.client.post(self.url, json.dumps(data), content_type="application/json", HTTP_X_REPORT_OWNER=self.owner)

    def test_01_create_and_read(self):
        self.assertEqual(self.submit().status_code, 201)
        response = self.client.get(self.url, HTTP_X_REPORT_OWNER=self.owner)
        report = response.json()["reports"][0]
        self.assertEqual(report["defense"]["description"], self.description)
        self.assertFalse(report["can_submit_defense"])
        self.assertNotContains(response, "def-private-token")
        self.assertNotContains(response, "def-private-session")

    def test_02_no_economic_effect(self):
        self.assertEqual(self.submit().status_code, 201)
        self.report.refresh_from_db()
        self.payment.refresh_from_db()
        self.assertEqual(self.report.status, "IN_REVIEW")
        self.assertEqual(self.payment.status, "AUTHORIZED")
        self.assertEqual(self.payment.amount, 15000)
        self.assertFalse(SubscriptionBreachResolution.objects.exists())

    def test_03_duplicate(self):
        self.assertEqual(self.submit().status_code, 201)
        self.assertEqual(self.submit(description="Otro descargo distinto que no debe guardarse").status_code, 409)
        self.assertEqual(SubscriptionReportDefense.objects.get().description, self.description)

    def test_04_other_producer(self):
        self.client.force_login(self.other.user)
        self.owner = str(self.other.user_id)
        self.assertEqual(self.submit().status_code, 404)
        self.assertEqual(self.client.get(self.url, HTTP_X_REPORT_OWNER=self.owner).json()["reports"], [])

    def test_05_artist_denied(self):
        self.client.force_login(self.artist.user)
        self.owner = str(self.artist.user_id)
        self.assertEqual(self.submit().status_code, 403)
        self.assertEqual(self.client.get(self.url, HTTP_X_REPORT_OWNER=self.owner).status_code, 403)

    def test_06_anonymous_denied(self):
        self.client.logout()
        self.assertEqual(self.client.get(self.url).status_code, 401)
        self.assertEqual(self.submit().status_code, 401)

    def test_07_wrong_identity(self):
        self.owner = str(self.other.user_id)
        self.assertEqual(self.submit().status_code, 409)
        self.assertEqual(self.client.get(self.url, HTTP_X_REPORT_OWNER=self.owner).status_code, 409)
        self.assertEqual(self.client.get(self.url).status_code, 409)

    def test_08_closed_or_open_report(self):
        for status in ("OPEN", "RESOLVED", "DISMISSED"):
            with self.subTest(status=status):
                SubscriptionReport.objects.filter(pk=self.report.pk).update(status=status)
                self.assertEqual(self.submit().status_code, 409)
        self.assertFalse(SubscriptionReportDefense.objects.exists())

    def test_09_invalid_payload(self):
        for change in ({"description": " "}, {"description": "x"*2001}, {"description": "x"*25+chr(0)}, {"description": 123}, {"report_id": True}, {"report_id": 2**63}, {"status": "RESOLVED"}):
            with self.subTest(change=change):
                self.assertEqual(self.submit(**change).status_code, 400)
        self.assertFalse(SubscriptionReportDefense.objects.exists())

    def test_10_csrf(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.producer.user)
        response = client.post(self.url, json.dumps({"report_id":self.report.pk,"description":self.description}), content_type="application/json", HTTP_X_REPORT_OWNER=self.owner)
        self.assertEqual(response.status_code, 403)

    def test_11_database_uniqueness_and_protection(self):
        self.assertEqual(self.submit().status_code, 201)
        with self.assertRaises(IntegrityError), transaction.atomic():
            SubscriptionReportDefense.objects.create(report=self.report, description=self.description)
        with self.assertRaises(ProtectedError):
            self.report.delete()

    def test_12_admin_read_only_escaped(self):
        self.assertEqual(self.submit(description="<script>defense_test()</script> texto de prueba").status_code, 201)
        self.client.force_login(self.admin_user)
        url = reverse("admin:app_subscriptionreport_change", args=[self.report.pk])
        response = self.client.get(url)
        self.assertContains(response, "&lt;script&gt;defense_test()&lt;/script&gt;")
        self.assertNotContains(response, "<script>defense_test()</script>")
        response = self.client.post(url, {"status":"IN_REVIEW", "resolution":"", "producer_defense":"alterado", "_save":"Save"})
        self.assertEqual(response.status_code, 302)
        self.assertIn("defense_test()", SubscriptionReportDefense.objects.get().description)

    def test_13_closed_account_denied(self):
        self.assertEqual(self.client.get(self.url, HTTP_X_REPORT_OWNER=self.owner).status_code, 200)
        Usuario.objects.filter(pk=self.producer.pk).update(cuenta_cerrada_en=timezone.now())
        self.assertEqual(self.submit().status_code, 401)
        self.assertEqual(self.client.get(self.url, HTTP_X_REPORT_OWNER=self.owner).status_code, 401)
        self.assertFalse(SubscriptionReportDefense.objects.filter(report_id=self.report.pk).exists())
        self.assertFalse(SubscriptionBreachResolution.objects.filter(report_id=self.report.pk).exists())
        self.report.refresh_from_db()
        self.payment.refresh_from_db()
        self.assertEqual(self.report.status, "IN_REVIEW")
        self.assertEqual(self.payment.status, "AUTHORIZED")
