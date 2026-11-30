"""Historical obligations and fail-closed validation."""
from copy import deepcopy
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch, Mock
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.test import TransactionTestCase, override_settings
from django.utils import timezone
from .models import (Usuario, Suscripcion, WebpayTransaction, SubscriptionReport,
                     SubscriptionBreachDecision, SubscriptionBreachResolution,
                     SubscriptionPenaltyPolicyAcceptance)
from .subscription_penalty_policy import current_policy
from .subscription_quotes import create_quote
from .webpay_checkout_guard import create_pending_webpay_order
from .subscription_breach_obligations import register_breach_obligations

POLICY = {"version": "test-obligations-v1", "text": "Condiciones ficticias de penalizacion para pruebas.", "fine_amount_clp": 1000}

from django.db import connection, transaction
from .subscription_refunds import process_refund, reconcile_refund

@override_settings(SUBSCRIPTION_PENALTY_POLICY=POLICY, SUBSCRIPTION_REFUND_PROCESSING_ENABLED=True)
class SubscriptionRefundTests(TransactionTestCase):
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

    def prepare(self):
        self.row, _ = self.register()
        self.gateway = Mock()
        self.before = {"status": "AUTHORIZED", "response_code": 0, "buy_order": self.payment.buy_order,
                       "session_id": self.payment.session_id, "amount": 15000}
        self.after = {**self.before, "status": "NULLIFIED", "balance": 0}
        self.gateway.status.side_effect = [self.before, self.after]
        self.gateway.refund.return_value = {"type": "NULLIFIED", "response_code": 0,
                                            "nullified_amount": 15000, "balance": 0,
                                            "authorization_code": "123456"}

    def run_refund(self, actor=None):
        return process_refund(resolution_id=self.row.pk, actor_id=(actor or self.admin).pk, gateway=self.gateway)

    def reconcile(self, actor=None):
        return reconcile_refund(resolution_id=self.row.pk, actor_id=(actor or self.admin).pk, gateway=self.gateway)

    def state(self, expected):
        self.row.refresh_from_db()
        self.assertEqual(self.row.refund_status, expected)
        self.assertEqual(self.row.fine_status, "PENDING")
        self.assertEqual(bool(self.row.refund_confirmed_at), expected == "CONFIRMED")
        self.payment.refresh_from_db()
        self.assertEqual(self.payment.status, "AUTHORIZED")
        self.assertEqual(self.payment.amount, Decimal("15000.00"))

    def test_01_disabled_default(self):
        self.prepare()
        with self.settings(SUBSCRIPTION_REFUND_PROCESSING_ENABLED=False):
            with self.assertRaises(ValidationError):
                self.run_refund()
        self.assertEqual(self.gateway.mock_calls, [])
        self.state("PENDING")

    def test_02_nullification_confirmed(self):
        self.prepare()
        self.assertEqual(self.run_refund(), "CONFIRMED")
        self.gateway.refund.assert_called_once_with(self.payment.webpay_token, 15000)
        self.state("CONFIRMED")
        self.assertIn(":NULLIFIED", self.row.refund_reference)
        self.assertNotIn(self.payment.webpay_token, self.row.refund_reference)

    def test_03_reversal_confirmed(self):
        self.prepare()
        self.gateway.refund.return_value = {"type": "REVERSED"}
        self.gateway.status.side_effect = [self.before, {**self.before, "status": "REVERSED"}]
        self.assertEqual(self.run_refund(), "CONFIRMED")
        self.state("CONFIRMED")

    def test_04_timeout_no_retry(self):
        self.prepare()
        self.gateway.refund.side_effect = TimeoutError("fake sensitive token")
        self.assertEqual(self.run_refund(), "REVIEW_REQUIRED")
        self.assertEqual(self.run_refund(), "REVIEW_REQUIRED")
        self.gateway.refund.assert_called_once()
        self.state("REVIEW_REQUIRED")

    def test_05_reconciliation_only_queries(self):
        self.prepare()
        self.gateway.refund.side_effect = TimeoutError()
        self.run_refund()
        self.gateway.status.side_effect = None
        self.gateway.status.return_value = self.after
        self.assertEqual(self.reconcile(), "CONFIRMED")
        self.gateway.refund.assert_called_once()
        self.state("CONFIRMED")

    def test_06_mismatched_preflight(self):
        self.prepare()
        self.gateway.status.side_effect = [{**self.before, "buy_order": "another-order"}]
        self.assertEqual(self.run_refund(), "REVIEW_REQUIRED")
        self.gateway.refund.assert_not_called()
        self.state("REVIEW_REQUIRED")

    def test_07_partial_preflight(self):
        self.prepare()
        self.gateway.status.side_effect = [{**self.before, "status": "PARTIALLY_NULLIFIED", "balance": 5000}]
        self.assertEqual(self.run_refund(), "REVIEW_REQUIRED")
        self.gateway.refund.assert_not_called()

    def test_08_rejected_refund(self):
        self.prepare()
        self.gateway.refund.return_value = {"type": "NULLIFIED", "response_code": -1, "balance": 0}
        self.assertEqual(self.run_refund(), "REVIEW_REQUIRED")
        self.state("REVIEW_REQUIRED")

    def test_09_no_terminal_confirmation(self):
        self.prepare()
        self.gateway.status.side_effect = [self.before, self.before]
        self.assertEqual(self.run_refund(), "REVIEW_REQUIRED")
        self.state("REVIEW_REQUIRED")

    def test_10_non_admin_and_conflict(self):
        self.prepare()
        with self.assertRaises(ValidationError):
            self.run_refund(actor=self.artist.user)
        user = self.producer.user
        user.is_staff = user.is_superuser = True
        user.save(update_fields=["is_staff", "is_superuser"])
        with self.assertRaises(ValidationError):
            self.run_refund(actor=user)
        self.assertEqual(self.gateway.mock_calls, [])
        self.state("PENDING")

    def test_11_claim_persisted_before_provider(self):
        self.prepare()
        def check_claim(token, amount):
            self.assertFalse(connection.in_atomic_block)
            self.row.refresh_from_db()
            self.assertEqual(self.row.refund_status, "PROCESSING")
            self.assertEqual(self.run_refund(), "PROCESSING")
            return {"type": "NULLIFIED", "response_code": 0, "nullified_amount": 15000,
                    "balance": 0, "authorization_code": "123456"}
        self.gateway.refund.side_effect = check_claim
        self.assertEqual(self.run_refund(), "CONFIRMED")
        self.gateway.refund.assert_called_once()

    def test_12_confirmed_not_repeated(self):
        self.prepare()
        self.run_refund()
        count = len(self.gateway.mock_calls)
        self.assertEqual(self.run_refund(), "CONFIRMED")
        self.assertEqual(self.reconcile(), "CONFIRMED")
        self.assertEqual(len(self.gateway.mock_calls), count)

    def test_13_reject_outer_transaction(self):
        self.prepare()
        with transaction.atomic():
            with self.assertRaises(ValidationError):
                self.run_refund()
        self.assertEqual(self.gateway.mock_calls, [])
        self.state("PENDING")

    def test_14_reconciliation_not_confirmed_if_mismatch(self):
        self.prepare()
        self.gateway.refund.side_effect = TimeoutError()
        self.run_refund()
        self.gateway.status.side_effect = None
        self.gateway.status.return_value = {**self.after, "amount": 100}
        self.assertEqual(self.reconcile(), "REVIEW_REQUIRED")
        self.state("REVIEW_REQUIRED")
        self.gateway.refund.assert_called_once()

    def test_15_stale_processing_can_only_reconcile(self):
        self.prepare()
        SubscriptionBreachResolution.objects.filter(pk=self.row.pk).update(
            refund_status="PROCESSING", refund_reference="attempt:crash:actor:1",
            updated_at=timezone.now() - timedelta(minutes=16))
        self.gateway.status.side_effect = [self.after]
        self.assertEqual(self.reconcile(), "CONFIRMED")
        self.gateway.refund.assert_not_called()
        self.state("CONFIRMED")
