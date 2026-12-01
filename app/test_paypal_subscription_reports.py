"""PayPal reports use synthetic commercial evidence, not live payments."""
from django.contrib.admin import AdminSite
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from . import test_paypal_subscription_contract as fixtures
from .admin_subscription_reports import SubscriptionReportAdmin
from .models import SubscriptionReport, SubscriptionReportDefense, SubscriptionBreachResolution, Usuario, WebpayTransaction
from .paypal_subscription_activation import activate_paypal_subscription
from .paypal_subscription_persistence import persist_paypal_subscription_contract
from .subscription_breach_obligations import register_breach_obligations
from .subscription_reports_api import subscription_reports_api
from .subscription_defenses_api import subscription_defenses_api


@override_settings(PAYPAL_SANDBOX_ENABLED=False,
    PAYPAL_COMMERCIAL_FULFILLMENT_ENABLED=True, PAYPAL_SUBSCRIPTION_ACTIVATION_ENABLED=True)
class PayPalSubscriptionReportTests(TestCase):
    subscription = fixtures.PayPalSubscriptionContractTests.subscription
    capture = fixtures.PayPalSubscriptionContractTests.capture

    def setUp(self):
        fixtures.PayPalSubscriptionContractTests.setUp(self)
        self.reports = reverse(subscription_reports_api)
        self.defenses = reverse(subscription_defenses_api)
        self.producer = self.plan.user
        self.payload = {"subscription_id": self.plan.pk, "reason": "MISSING_BENEFITS",
                        "description": "Los beneficios originales no fueron entregados."}

    def activate(self):
        attempt = self.capture()
        activate_paypal_subscription(buyer_id=self.buyer.pk, attempt_id=attempt.public_id)
        self.order.refresh_from_db()
        return attempt

    def post_report(self, user=None):
        self.client.force_login(user or self.buyer)
        return self.client.post(self.reports, self.payload, content_type="application/json")

    def create_report(self):
        self.activate()
        response = self.post_report()
        self.assertEqual(response.status_code, 201, response.content)
        return SubscriptionReport.objects.get()

    def raw_report(self, **changes):
        values = dict(artist=self.artist, producer=self.producer, subscription=self.plan,
                      payment_order=self.order, reason="OTHER", description="Prueba de origen contractual.")
        values.update(changes)
        return SubscriptionReport.objects.create(**values)

    def legacy_payment(self):
        return WebpayTransaction.objects.create(user=self.buyer, suscripcion=self.plan,
            buy_order="ddpb90-report-legacy", session_id="fixture", amount=1190,
            status=WebpayTransaction.ESTADO_AUTORIZADO, fulfilled_at=timezone.now(),
            suscripcion_snapshot={"detalle": "Contrato Webpay"})

    def test_fulfilled_paypal_report_and_private_history(self):
        row = self.create_report()
        self.assertEqual(row.payment_order_id, self.order.pk)
        self.assertIsNone(row.payment_id)
        self.assertFalse(WebpayTransaction.objects.exists())
        self.plan.detalle = "Nuevo titulo"
        self.plan.save(update_fields=["detalle"])
        payload = self.client.get(self.reports).json()["reports"][0]
        self.assertEqual(payload["subscription_title"], self.order.subscription_snapshot["detalle"])
        self.assertEqual(payload["contract_started_at"], self.order.commercial_fulfilled_at.isoformat())
        self.assertNotIn("capture_reference", payload)

    def test_duplicate_open_report_rejected(self):
        self.create_report()
        self.assertEqual(self.post_report().status_code, 409)
        self.assertEqual(SubscriptionReport.objects.count(), 1)

    def test_other_artist_cannot_read_or_create(self):
        self.create_report()
        self.assertEqual(self.post_report(self.other).status_code, 404)
        self.assertEqual(self.client.get(self.reports).json()["reports"], [])

    def test_prepared_contract_cannot_create_report(self):
        attempt = self.capture()
        persist_paypal_subscription_contract(buyer_id=self.buyer.pk, attempt_id=attempt.public_id)
        self.assertEqual(self.post_report().status_code, 404)
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.raw_report()

    def test_sandbox_cannot_create_report(self):
        self.capture(environment="TEST")
        self.assertEqual(self.post_report().status_code, 404)
        self.assertFalse(SubscriptionReport.objects.exists())

    def test_producer_can_read_and_defend(self):
        row = self.create_report()
        row.status = "IN_REVIEW"
        row.save(update_fields=["status"])
        self.client.force_login(self.producer.user)
        headers = {"HTTP_X_REPORT_OWNER": str(self.producer.user_id)}
        result = self.client.get(self.defenses, **headers)
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json()["reports"][0]["subscription_title"], self.order.subscription_snapshot["detalle"])
        response = self.client.post(self.defenses, {"report_id": row.pk,
            "description": "Descargo del productor sobre los beneficios."}, content_type="application/json", **headers)
        self.assertEqual(response.status_code, 201, response.content)
        self.assertTrue(SubscriptionReportDefense.objects.filter(report=row).exists())

    def test_admin_reads_original_contract(self):
        row = self.create_report()
        admin = SubscriptionReportAdmin(SubscriptionReport, AdminSite())
        self.assertIn("PayPal", str(admin.payment_details(row)))
        self.assertIn("Contrato original", str(admin.contract_details(row)))

    def test_database_rejects_wrong_buyer(self):
        self.activate()
        other = Usuario.objects.get(user=self.other)
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.raw_report(artist=other)

    def test_database_rejects_two_origins(self):
        self.activate()
        payment = self.legacy_payment()
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.raw_report(payment=payment)

    def test_database_rejects_origin_changes_and_deletion(self):
        row = self.create_report()
        payment = self.legacy_payment()
        with self.assertRaises(IntegrityError), transaction.atomic():
            SubscriptionReport.objects.filter(pk=row.pk).update(payment_order=None, payment=payment)
        with self.assertRaises(IntegrityError), transaction.atomic():
            SubscriptionReport.objects.filter(pk=row.pk).delete()
        row.refresh_from_db()
        self.assertEqual(row.payment_order_id, self.order.pk)

    def test_webpay_resolution_rejected_for_paypal_report(self):
        row = self.create_report()
        staff = User.objects.create_superuser(username="ddpb90-report-admin", password=None)
        with self.assertRaises(ValidationError):
            register_breach_obligations(report_id=row.pk, approver_id=staff.pk)
        payment = self.legacy_payment()
        with self.assertRaises(IntegrityError), transaction.atomic():
            SubscriptionBreachResolution.objects.create(report=row, payment=payment, approved_by=staff,
                policy_reference="fixture", fine_amount_clp=100, refund_amount_clp=1190)
        self.assertFalse(SubscriptionBreachResolution.objects.exists())

    def test_latest_webpay_payment_still_selected(self):
        self.activate()
        payment = self.legacy_payment()
        self.assertEqual(self.post_report().status_code, 201)
        row = SubscriptionReport.objects.get()
        self.assertEqual(row.payment_id, payment.pk)
        self.assertIsNone(row.payment_order_id)

    def test_reports_remain_available_with_payment_flags_disabled(self):
        self.activate()
        with self.settings(PAYPAL_COMMERCIAL_FULFILLMENT_ENABLED=False, PAYPAL_SUBSCRIPTION_ACTIVATION_ENABLED=False):
            self.assertEqual(self.post_report().status_code, 201)
            self.assertEqual(self.client.get(self.reports).status_code, 200)
