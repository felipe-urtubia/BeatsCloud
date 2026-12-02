"""HTTP administrative simulation and DB integrity, without provider calls."""
from unittest.mock import patch
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.urls import reverse
from . import test_paypal_academic_refund_requests as fixture
from .models import (AcademicSubscriptionRefundRequest, AcademicSubscriptionRefundConfirmation,
    PayPalSubscriptionBreachObligation, SubscriptionBreachResolution, WebpayTransaction)
from .paypal_academic_refund_confirmation import confirm_academic_refund


@override_settings(SECURE_SSL_REDIRECT=False)
class AcademicRefundConfirmationTests(TestCase):
    post = fixture.AcademicRefundRequestTests.post
    submit = fixture.AcademicRefundRequestTests.submit
    start = fixture.AcademicRefundRequestTests.start
    defense = fixture.AcademicRefundRequestTests.defense
    assert_status = fixture.AcademicRefundRequestTests.assert_status
    resolve = fixture.AcademicRefundRequestTests.resolve
    register = fixture.AcademicRefundRequestTests.register

    def setUp(self):
        fixture.AcademicRefundRequestTests.setUp(self)
        self.url = reverse("admin:app_subscriptionreport_changelist")
        self.resolve()

    def confirm(self, row, actor=None, enabled=True):
        with patch("app.paypal_academic_refund_confirmation.academic_runtime_ready", return_value=enabled), patch("app.paypal_academic_refund_requests.academic_runtime_ready", return_value=enabled):
            return confirm_academic_refund(request_id=row.pk, actor_id=(actor or self.admin).pk)

    def action(self, operation, confirmed=False):
        name = "register_academic_refund_action" if operation == "register" else "confirm_academic_refund_action"
        data = {"action":name, "_selected_action":str(self.report.pk), "index":"0"}
        if confirmed: data["confirm_academic_operation"] = operation
        with patch("beatcloud.academic_sandbox_runtime.academic_runtime_ready", return_value=True), patch("app.paypal_academic_refund_confirmation.academic_runtime_ready", return_value=True), patch("app.paypal_academic_refund_requests.academic_runtime_ready", return_value=True):
            return self.client.post(self.url, data)

    def test_http_registration_and_confirmation(self):
        register_page = self.action("register")
        self.assertContains(register_page, "Confirmar simulacion")
        self.assertContains(register_page, "En esta etapa no cambia la vigencia.")
        self.assertFalse(AcademicSubscriptionRefundRequest.objects.exists())
        self.assertEqual(self.action("register",True).status_code,302)
        confirm_page = self.action("confirm")
        self.assertContains(confirm_page, "Confirmar simulacion")
        self.assertContains(confirm_page, "se revocan los beneficios")
        self.assertNotContains(confirm_page, "En esta etapa no cambia la vigencia.")
        self.assertFalse(AcademicSubscriptionRefundConfirmation.objects.exists())
        self.assertEqual(self.action("confirm",True).status_code,302)
        self.assertEqual(AcademicSubscriptionRefundConfirmation.objects.count(),1)
        self.assertEqual(self.action("confirm",True).status_code,302)
        self.assertEqual(AcademicSubscriptionRefundConfirmation.objects.count(),1)

    def test_confirmation_requires_request(self):
        self.assertEqual(self.action("confirm",True).status_code,302)
        self.assertFalse(AcademicSubscriptionRefundConfirmation.objects.exists())
        self.assertFalse(AcademicSubscriptionRefundRequest.objects.exists())

    def test_disabled_and_unauthorized(self):
        row,_=self.register()
        with self.assertRaises(ValidationError): self.confirm(row,enabled=False)
        with self.assertRaises(ValidationError): self.confirm(row,actor=self.other)
        self.buyer.is_staff=self.buyer.is_superuser=True
        self.buyer.save(update_fields=["is_staff","is_superuser"])
        with self.assertRaises(ValidationError): self.confirm(row,actor=self.buyer)
        self.assertFalse(AcademicSubscriptionRefundConfirmation.objects.exists())

    def test_idempotency_and_no_commercial_effect(self):
        row,_=self.register()
        first,created=self.confirm(row)
        self.assertTrue(created)
        second,created=self.confirm(row)
        self.assertFalse(created)
        self.assertEqual(first.pk,second.pk)
        self.assertEqual(first.confirmed_by_id,self.admin.pk)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status,"TEST_COMPLETED")
        self.assertFalse(PayPalSubscriptionBreachObligation.objects.exists())
        self.assertFalse(SubscriptionBreachResolution.objects.exists())
        self.assertFalse(WebpayTransaction.objects.exists())

    def test_database_immutable_unique_and_actor(self):
        row,_=self.register()
        with self.assertRaises(IntegrityError), transaction.atomic():
            AcademicSubscriptionRefundConfirmation.objects.create(request=row,confirmed_by=self.other)
        result,_=self.confirm(row)
        with self.assertRaises(IntegrityError), transaction.atomic():
            AcademicSubscriptionRefundConfirmation.objects.create(request=row,confirmed_by=self.admin)
        with self.assertRaises(IntegrityError), transaction.atomic():
            AcademicSubscriptionRefundConfirmation.objects.filter(pk=result.pk).update(confirmed_by=self.other)
        with self.assertRaises(IntegrityError), transaction.atomic():
            AcademicSubscriptionRefundConfirmation.objects.filter(pk=result.pk).delete()
        self.assertEqual(AcademicSubscriptionRefundConfirmation.objects.count(),1)
