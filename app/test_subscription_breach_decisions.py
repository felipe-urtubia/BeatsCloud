"""Pruebas de la confirmacion administrativa explicita."""
from django.contrib.auth.models import User
from django.db import IntegrityError, transaction
from django.db.models.deletion import ProtectedError
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from .models import (
    SubscriptionBreachDecision, SubscriptionBreachResolution,
    SubscriptionReport, SubscriptionReportDefense, Suscripcion,
    Usuario, WebpayTransaction,
)


@override_settings(SECURE_SSL_REDIRECT=False)
class SubscriptionBreachDecisionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.artist = Usuario.objects.create(user=User.objects.create_user(username="decision_artist"), tipo_usu=Usuario.ARTISTA)
        cls.producer = Usuario.objects.create(user=User.objects.create_user(username="decision_producer"), tipo_usu=Usuario.PRODUCTOR)
        cls.admin = User.objects.create_superuser(username="decision_admin", password="test-password")
        cls.plan = Suscripcion.objects.create(user=cls.producer, detalle="Plan prueba", precio=15000)
        cls.payment = WebpayTransaction.objects.create(user=cls.artist.user, suscripcion=cls.plan, buy_order="decision-order", session_id="decision-private-session", webpay_token="decision-private-token", amount=15000, fulfilled_at=timezone.now(), status="AUTHORIZED")
        cls.report = SubscriptionReport.objects.create(artist=cls.artist, producer=cls.producer, subscription=cls.plan, payment=cls.payment, reason="MISSING_BENEFITS", description="Beneficios pactados no entregados al artista.", status="IN_REVIEW")
        cls.note = "Se reviso el descargo y los antecedentes del contrato original."
        cls.resolution = "Se confirma que no se entregaron los beneficios del contrato."

    def setUp(self):
        self.client.force_login(self.admin)
        self.url = reverse("admin:app_subscriptionreport_change", args=[self.report.pk])

    def submit(self, **changes):
        data = {"status":"RESOLVED", "resolution":self.resolution, "confirm_breach":"on", "defense_review_note":self.note, "_save":"Save"}
        data.update(changes)
        return self.client.post(self.url, data)

    def assert_no_decision(self):
        self.assertFalse(SubscriptionBreachDecision.objects.exists())
        self.assertFalse(SubscriptionBreachResolution.objects.exists())
        self.payment.refresh_from_db()
        self.assertEqual(self.payment.status, "AUTHORIZED")
        self.assertEqual(self.payment.amount, 15000)

    def test_01_confirm_with_defense(self):
        defense = SubscriptionReportDefense.objects.create(report=self.report, description="Descargo presentado por el productor para revision.")
        self.assertEqual(self.submit().status_code, 302)
        self.report.refresh_from_db()
        decision = SubscriptionBreachDecision.objects.get(report=self.report)
        self.assertEqual(self.report.status, "RESOLVED")
        self.assertEqual(decision.decided_by_id, self.admin.pk)
        self.assertEqual(decision.defense_review_note, self.note)
        self.assertTrue(decision.defense_present)
        self.assertTrue(SubscriptionReportDefense.objects.filter(pk=defense.pk).exists())
        self.assertFalse(SubscriptionBreachResolution.objects.exists())
        self.payment.refresh_from_db()
        self.assertEqual(self.payment.status, "AUTHORIZED")
        self.assertEqual(self.payment.amount, 15000)

    def test_02_no_defense_requires_documentation(self):
        self.assertEqual(self.submit(defense_review_note="").status_code, 200)
        self.assert_no_decision()
        self.report.refresh_from_db()
        self.assertEqual(self.report.status, "IN_REVIEW")

    def test_03_no_defense_manual_attestation(self):
        note = "Se documento la notificacion y el plazo de respuesta; no se recibio descargo."
        self.assertEqual(self.submit(defense_review_note=note).status_code, 302)
        decision = SubscriptionBreachDecision.objects.get(report=self.report)
        self.assertFalse(decision.defense_present)
        self.assertEqual(decision.defense_review_note, note)

    def test_04_cannot_confirm_dismissal(self):
        self.assertEqual(self.submit(status="DISMISSED").status_code, 200)
        self.assert_no_decision()

    def test_05_cannot_skip_review(self):
        SubscriptionReport.objects.filter(pk=self.report.pk).update(status="OPEN")
        self.assertEqual(self.submit().status_code, 200)
        self.assert_no_decision()

    def test_06_legacy_resolution_is_not_confirmation(self):
        self.assertEqual(self.submit(confirm_breach="", defense_review_note="").status_code, 302)
        self.report.refresh_from_db()
        self.assertEqual(self.report.status, "RESOLVED")
        self.assert_no_decision()

    def test_07_note_without_confirmation_is_rejected(self):
        self.assertEqual(self.submit(confirm_breach="").status_code, 200)
        self.assert_no_decision()

    def test_08_no_conflict_of_interest(self):
        user = self.producer.user
        user.is_staff = user.is_superuser = True
        user.save(update_fields=["is_staff", "is_superuser"])
        self.client.force_login(user)
        self.assertIn(self.submit().status_code, (302,403,404))
        self.assert_no_decision()

    def test_09_terminal_readonly_and_escaped_note(self):
        note = "<script>decision_test()</script> Antecedentes revisados."
        self.assertEqual(self.submit(defense_review_note=note).status_code, 302)
        response = self.client.get(self.url)
        self.assertContains(response, "&lt;script&gt;decision_test()&lt;/script&gt;")
        self.assertNotContains(response, "<script>decision_test()</script>")
        self.assertNotContains(response, "decision-private-token")
        self.assertEqual(self.submit(defense_review_note="Intento de alterar decision anterior.").status_code, 403)
        self.assertEqual(SubscriptionBreachDecision.objects.get().defense_review_note, note)

    def test_10_unique_and_protected_decision(self):
        self.assertEqual(self.submit().status_code, 302)
        with self.assertRaises(IntegrityError), transaction.atomic():
            SubscriptionBreachDecision.objects.create(report=self.report, decided_by=self.admin, defense_review_note=self.note)
        with self.assertRaises(ProtectedError):
            self.report.delete()
        with self.assertRaises(ProtectedError):
            self.admin.delete()
