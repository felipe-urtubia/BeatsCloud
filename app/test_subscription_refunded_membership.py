"""Revocacion de beneficios sin borrar el historial comercial."""
from datetime import timedelta
from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.utils import timezone
from .models import (Usuario, Suscripcion, WebpayTransaction, SubscriptionReport,
                     SubscriptionBreachResolution)
from .subscription_membership import (has_active_subscription, active_subscription_ids,
                                      subscription_periods, valid_subscription_payments)
from .subscription_payment_records import contract_period


@override_settings(SECURE_SSL_REDIRECT=False)
class RefundedMembershipTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.artist = Usuario.objects.create(user=User.objects.create_user(username="refund_member_artist"), tipo_usu=Usuario.ARTISTA)
        cls.producer = Usuario.objects.create(user=User.objects.create_user(username="refund_member_producer"), tipo_usu=Usuario.PRODUCTOR)
        cls.admin = User.objects.create_superuser(username="refund_member_admin", password="test-only")
        cls.plan = Suscripcion.objects.create(user=cls.producer, detalle="Plan", precio=15000)
        cls.payment = WebpayTransaction.objects.create(user=cls.artist.user, suscripcion=cls.plan,
            buy_order="refund-member-order", session_id="refund-member-session", amount=15000,
            status="AUTHORIZED", fulfilled_at=timezone.now()-timedelta(days=1),
            suscripcion_snapshot={"detalle":"Plan", "descripcion":"", "beneficios":[], "precio":15000})
        cls.artist.sus.add(cls.plan)
        cls.report = SubscriptionReport.objects.create(artist=cls.artist, producer=cls.producer,
            subscription=cls.plan, payment=cls.payment, reason="MISSING_BENEFITS",
            description="No se entregaron los beneficios del plan.", status="RESOLVED",
            resolution="Se confirma el incumplimiento del contrato.", reviewed_by=cls.admin, reviewed_at=timezone.now())
        cls.row = SubscriptionBreachResolution.objects.create(report=cls.report, payment=cls.payment,
            approved_by=cls.admin, policy_reference="test-only", fine_amount_clp=1000, refund_amount_clp=15000)

    def confirm(self):
        SubscriptionBreachResolution.objects.filter(pk=self.row.pk).update(
            refund_status="CONFIRMED", refund_reference="test-only:NULLIFIED", refund_confirmed_at=timezone.now())

    def active(self):
        return has_active_subscription(self.artist.user_id, self.plan.pk)

    def test_01_pending_keeps_access(self):
        self.assertTrue(self.active())
        self.assertIn(self.plan.pk, active_subscription_ids(self.artist.user_id))

    def test_02_processing_keeps_access(self):
        SubscriptionBreachResolution.objects.filter(pk=self.row.pk).update(refund_status="PROCESSING")
        self.assertTrue(self.active())

    def test_03_review_keeps_access(self):
        SubscriptionBreachResolution.objects.filter(pk=self.row.pk).update(refund_status="REVIEW_REQUIRED")
        self.assertTrue(self.active())

    def test_04_confirmed_revokes_access(self):
        self.confirm()
        self.assertFalse(self.active())
        self.assertNotIn(self.plan.pk, active_subscription_ids(self.artist.user_id))
        self.assertFalse(subscription_periods(self.artist.user_id)[self.plan.pk]["active"])

    def test_05_history_preserved(self):
        self.confirm()
        self.payment.refresh_from_db()
        self.assertEqual(self.payment.status, "AUTHORIZED")
        self.assertEqual(self.payment.amount, 15000)
        self.assertTrue(valid_subscription_payments(self.artist.user_id).filter(pk=self.payment.pk).exists())
        self.assertTrue(SubscriptionReport.objects.filter(pk=self.report.pk).exists())
        self.assertFalse(contract_period(self.payment)["active"])
        self.assertTrue(contract_period(self.payment)["refunded"])

    def test_06_new_contract_is_independent(self):
        self.confirm()
        WebpayTransaction.objects.create(user=self.artist.user, suscripcion=self.plan, buy_order="renewed-order",
            session_id="renewed-session", amount=15000, status="AUTHORIZED", fulfilled_at=timezone.now())
        self.assertTrue(self.active())

    def test_07_no_fallback_to_older_contract(self):
        WebpayTransaction.objects.create(user=self.artist.user, suscripcion=self.plan, buy_order="older-order",
            session_id="older-session", amount=15000, status="AUTHORIZED", fulfilled_at=timezone.now()-timedelta(days=2))
        self.confirm()
        self.assertFalse(self.active())

    def test_08_other_plan_unaffected(self):
        other = Suscripcion.objects.create(user=self.producer, detalle="Otro", precio=10000)
        WebpayTransaction.objects.create(user=self.artist.user, suscripcion=other, buy_order="other-order",
            session_id="other-session", amount=10000, status="AUTHORIZED", fulfilled_at=timezone.now())
        self.confirm()
        self.assertTrue(has_active_subscription(self.artist.user_id, other.pk))

    def test_09_artist_history_and_receipt(self):
        self.confirm()
        self.client.force_login(self.artist.user)
        headers = {"HTTP_X_SUBSCRIPTION_OWNER": str(self.artist.user_id)}
        response = self.client.get("/api/subscription-payments/history/", **headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["payments"][0]["state"], "refunded")
        response = self.client.get("/api/subscription-payments/receipt/", {"transaction_id": self.payment.pk}, **headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["receipt"]["state"], "refunded")
        self.assertFalse(response.json()["receipt"]["period"]["active"])

    def test_10_producer_history_filters(self):
        self.confirm()
        self.client.force_login(self.producer.user)
        headers = {"HTTP_X_SUBSCRIPTION_OWNER": str(self.producer.user_id)}
        for status, expected in [("all", 1), ("refunded", 1), ("active", 0), ("expired", 0)]:
            response = self.client.get("/api/subscription-contracts/received/", {"status":status}, **headers)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(len(response.json()["contracts"]), expected)
