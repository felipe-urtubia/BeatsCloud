"""Historical obligations and fail-closed validation."""
from copy import deepcopy
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings
from django.utils import timezone
from .models import (Usuario, Suscripcion, WebpayTransaction, SubscriptionReport,
                     SubscriptionBreachDecision, SubscriptionBreachResolution,
                     SubscriptionPenaltyPolicyAcceptance)
from .subscription_penalty_policy import current_policy
from .subscription_quotes import create_quote
from .webpay_checkout_guard import create_pending_webpay_order
from .subscription_breach_obligations import register_breach_obligations

POLICY = {"version": "test-obligations-v1", "text": "Condiciones ficticias de penalizacion para pruebas.", "fine_amount_clp": 1000}

@override_settings(SUBSCRIPTION_PENALTY_POLICY=POLICY)
class SubscriptionBreachObligationTests(TestCase):
    def setUp(self):
        self.artist = Usuario.objects.create(user=User.objects.create_user(username="ob_artist"), tipo_usu=Usuario.ARTISTA)
        self.producer = Usuario.objects.create(user=User.objects.create_user(username="ob_producer"), tipo_usu=Usuario.PRODUCTOR)
        self.admin = User.objects.create_superuser(username="ob_admin", password="test-only")
        self.plan = Suscripcion.objects.create(user=self.producer, detalle="Plan", descripcion="Servicios musicales", beneficios=["Mezcla"], precio=15000)
        terms = current_policy()
        self.acceptance = SubscriptionPenaltyPolicyAcceptance.objects.create(producer=self.producer, version=terms["version"], digest=terms["digest"], policy_text=terms["text"], fine_amount_clp=terms["fine_amount_clp"])
        with patch("app.webpay_reconciliation.reconcile_stale_pending_for_user"):
            quote = create_quote(self.artist.user_id, self.plan)
            self.payment = create_pending_webpay_order(user=self.artist.user, amount=15000, suscripcion=self.plan, quote_token=quote["quote_token"], policy_acceptance_digest=quote.get("penalty_policy", {}).get("digest"))
        self.payment.status = "AUTHORIZED"
        self.payment.webpay_token = "fake-ob-token"
        self.payment.fulfilled_at = timezone.now()
        self.payment.save(update_fields=["status", "webpay_token", "fulfilled_at"])
        self.report = self.make_report()

    def make_report(self):
        report = SubscriptionReport.objects.create(artist=self.artist, producer=self.producer, subscription=self.plan, payment=self.payment, reason="MISSING_BENEFITS", description="No se entregaron los beneficios contratados.", status="RESOLVED", resolution="Se confirma el incumplimiento del contrato original.", reviewed_by=self.admin, reviewed_at=timezone.now())
        SubscriptionBreachDecision.objects.create(report=report, decided_by=self.admin, defense_review_note="Se revisaron los antecedentes y descargos del caso.")
        return report

    def register(self, report=None, actor=None):
        return register_breach_obligations(report_id=(report or self.report).pk, approver_id=(actor or self.admin).pk)

    def reject(self, **kwargs):
        with self.assertRaises(ValidationError):
            self.register(**kwargs)
        self.assertFalse(SubscriptionBreachResolution.objects.exists())

    def update_evidence(self, **updates):
        data = deepcopy(self.payment.suscripcion_snapshot)
        data["penalty_policy"].update(updates)
        WebpayTransaction.objects.filter(pk=self.payment.pk).update(suscripcion_snapshot=data)

    def test_14_missing_artist_policy_proof(self):
        data = deepcopy(self.payment.suscripcion_snapshot)
        del data["artist_policy_acceptance"]
        WebpayTransaction.objects.filter(pk=self.payment.pk).update(suscripcion_snapshot=data)
        self.reject()

    def test_15_tampered_artist_policy_proof(self):
        for changes in ({"buyer_id": self.producer.user_id}, {"digest": "0" * 64}, {"version": "other"}, {"accepted_at": "invalid"}, {"accepted_at": (self.payment.timestamp + timedelta(seconds=1)).isoformat()}):
            with self.subTest(changes=changes):
                data = deepcopy(self.payment.suscripcion_snapshot)
                data["artist_policy_acceptance"].update(changes)
                WebpayTransaction.objects.filter(pk=self.payment.pk).update(suscripcion_snapshot=data)
                self.reject()

    def test_01_pending_obligations_no_payment_change(self):
        row, created = self.register()
        self.assertTrue(created)
        self.assertEqual((row.fine_amount_clp, row.refund_amount_clp), (1000, 15000))
        self.assertEqual((row.fine_status, row.refund_status), ("PENDING", "PENDING"))
        self.assertEqual(row.approved_by_id, self.admin.pk)
        self.payment.refresh_from_db()
        self.assertEqual(self.payment.status, "AUTHORIZED")
        self.assertEqual(self.payment.amount, Decimal("15000.00"))

    def test_02_idempotent(self):
        first, _ = self.register()
        second, created = self.register()
        self.assertFalse(created)
        self.assertEqual(first.pk, second.pk)
        self.assertEqual(SubscriptionBreachResolution.objects.count(), 1)

    def test_03_other_report_same_payment(self):
        self.register()
        other = self.make_report()
        with self.assertRaises(ValidationError):
            self.register(report=other)
        self.assertEqual(SubscriptionBreachResolution.objects.count(), 1)

    def test_04_missing_decision(self):
        SubscriptionBreachDecision.objects.filter(report=self.report).delete()
        self.reject()

    def test_05_unresolved_report(self):
        SubscriptionReport.objects.filter(pk=self.report.pk).update(status="IN_REVIEW")
        self.reject()

    def test_06_non_admin_and_conflict(self):
        self.reject(actor=self.artist.user)
        user = self.producer.user
        user.is_staff = user.is_superuser = True
        user.save(update_fields=["is_staff", "is_superuser"])
        self.reject(actor=user)

    def test_07_legacy_payment_no_retroactive_fine(self):
        WebpayTransaction.objects.filter(pk=self.payment.pk).update(suscripcion_snapshot={})
        self.reject()

    def test_08_tampered_evidence(self):
        for update in ({"fine_amount_clp": 1}, {"digest": "0" * 64}, {"producer_id": self.artist.pk}, {"accepted_at": "invalid"}):
            with self.subTest(update=update):
                self.update_evidence(**update)
                self.reject()

    def test_09_late_acceptance(self):
        SubscriptionPenaltyPolicyAcceptance.objects.filter(pk=self.acceptance.pk).update(accepted_at=self.payment.timestamp + timedelta(seconds=1))
        self.acceptance.refresh_from_db()
        self.update_evidence(accepted_at=self.acceptance.accepted_at.isoformat())
        self.reject()

    def test_10_policy_change_preserves_historical_amount(self):
        with self.settings(SUBSCRIPTION_PENALTY_POLICY=None):
            row, created = self.register()
        self.assertTrue(created)
        self.assertEqual(row.fine_amount_clp, 1000)

    def test_11_invalid_payment(self):
        for change in ({"archived_for_review": True}, {"status": "CANCELLED"}, {"webpay_token": None}, {"amount": Decimal("15000.50")}):
            with self.subTest(change=change):
                WebpayTransaction.objects.filter(pk=self.payment.pk).update(**change)
                self.reject()
                WebpayTransaction.objects.filter(pk=self.payment.pk).update(**{k: getattr(self.payment, k) for k in change})

    def test_12_inactive_admin(self):
        User.objects.filter(pk=self.admin.pk).update(is_active=False)
        self.reject()

    def test_13_admin_action_requires_confirmation(self):
        from django.urls import reverse
        self.client.force_login(self.admin)
        url = reverse("admin:app_subscriptionreport_changelist")
        data = {"action": "register_obligations", "_selected_action": str(self.report.pk), "index": "0"}
        with self.settings(SECURE_SSL_REDIRECT=False):
            response = self.client.post(url, data)
            self.assertContains(response, "Confirmar registro pendiente")
            self.assertFalse(SubscriptionBreachResolution.objects.exists())
            response = self.client.post(url, {**data, "confirm_obligations": "yes"})
            self.assertEqual(response.status_code, 302)
        self.assertEqual(SubscriptionBreachResolution.objects.count(), 1)
