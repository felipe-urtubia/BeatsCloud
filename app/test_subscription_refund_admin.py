"""Admin surface tests with fake SDK, never commercial requests."""
from unittest.mock import patch
from django.contrib.auth.models import User
from django.test import Client, TransactionTestCase, override_settings
from django.urls import reverse
from transbank.common.integration_type import IntegrationType
from . import test_subscription_refunds as fixtures
from .models import SubscriptionBreachResolution

FACTORY = "app.subscription_refund_gateway._new_transaction"


@override_settings(SUBSCRIPTION_PENALTY_POLICY=fixtures.POLICY,
    SUBSCRIPTION_REFUND_PROCESSING_ENABLED=True, SUBSCRIPTION_REFUND_SDK_TEST_ENABLED=True,
    TRANSBANK_INTEGRATION_TYPE=IntegrationType.TEST, SECURE_SSL_REDIRECT=False)
class RefundAdminTests(TransactionTestCase):
    make_report = fixtures.SubscriptionRefundTests.make_report
    register = fixtures.SubscriptionRefundTests.register
    prepare = fixtures.SubscriptionRefundTests.prepare
    state = fixtures.SubscriptionRefundTests.state

    def setUp(self):
        fixtures.SubscriptionRefundTests.setUp(self)
        self.prepare()
        self.url = reverse("admin:app_subscriptionbreachresolution_changelist")
        self.detail = reverse("admin:app_subscriptionbreachresolution_change", args=[self.row.pk])
        self.client.force_login(self.admin)

    def action(self, name="request_test_refund", confirm=False, **extra):
        data = {"action": name, "_selected_action": str(self.row.pk), "index": "0"}
        if confirm:
            data["confirm_refund_operation"] = "yes"
        return self.client.post(self.url, {**data, **extra})

    def test_01_read_only_panel(self):
        self.assertContains(self.client.get(self.url), "Solicitar devolucion (solo TEST)")
        response = self.client.get(self.detail)
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, self.payment.webpay_token)
        self.assertNotContains(response, self.payment.session_id)
        self.assertNotContains(response, 'name="fine_amount_clp"')

    def test_02_no_direct_change_add_delete(self):
        self.assertEqual(self.client.post(self.detail, {"fine_amount_clp": 1, "refund_status": "CONFIRMED"}).status_code, 403)
        self.assertEqual(self.client.get(reverse("admin:app_subscriptionbreachresolution_add")).status_code, 403)
        self.assertEqual(self.client.post(reverse("admin:app_subscriptionbreachresolution_delete", args=[self.row.pk]), {"post": "yes"}).status_code, 403)
        self.row.refresh_from_db()
        self.assertEqual(self.row.fine_amount_clp, 1000)
        self.state("PENDING")

    def test_03_staff_without_superuser_denied(self):
        staff = User.objects.create_user(username="staff_test", is_staff=True)
        self.client.force_login(staff)
        with patch(FACTORY) as factory:
            self.assertEqual(self.client.get(self.url).status_code, 403)
            self.assertEqual(self.action(confirm=True).status_code, 403)
            factory.assert_not_called()
        self.state("PENDING")

    def test_04_conflicted_superuser_cannot_operate(self):
        actor = self.producer.user
        actor.is_staff = actor.is_superuser = True
        actor.save(update_fields=["is_staff", "is_superuser"])
        self.client.force_login(actor)
        with patch(FACTORY) as factory:
            self.assertNotContains(self.client.get(self.url), str(self.payment.webpay_token))
            self.assertNotEqual(self.client.get(self.detail).status_code, 200)
            self.action(confirm=True)
            factory.assert_not_called()
        self.state("PENDING")

    def test_05_requires_confirmation(self):
        with patch(FACTORY) as factory:
            self.assertContains(self.action(), "Confirmar operacion TEST")
            self.assertContains(self.action("query_test_refund"), "Confirmar operacion TEST")
            factory.assert_not_called()
        self.state("PENDING")

    def test_06_process_and_no_duplicate(self):
        with patch(FACTORY, return_value=self.gateway) as factory:
            self.assertEqual(self.action(confirm=True).status_code, 302)
            self.assertEqual(self.action(confirm=True).status_code, 302)
            factory.assert_called_once()
        self.gateway.refund.assert_called_once_with(self.payment.webpay_token, 15000)
        self.state("CONFIRMED")

    def test_07_timeout_and_query_only(self):
        self.gateway.refund.side_effect = TimeoutError()
        with patch(FACTORY, return_value=self.gateway):
            self.action(confirm=True)
            self.state("REVIEW_REQUIRED")
            self.gateway.status.side_effect = None
            self.gateway.status.return_value = self.after
            self.action("query_test_refund", confirm=True)
        self.gateway.refund.assert_called_once()
        self.state("CONFIRMED")

    def test_08_disabled_and_live(self):
        with patch(FACTORY) as factory:
            with self.settings(SUBSCRIPTION_REFUND_SDK_TEST_ENABLED=False):
                self.action(confirm=True)
            with self.settings(TRANSBANK_INTEGRATION_TYPE=IntegrationType.LIVE):
                self.action(confirm=True)
                self.action("query_test_refund", confirm=True)
            factory.assert_not_called()
        self.state("PENDING")

    def test_09_no_bulk_or_multiple_selection(self):
        with patch(FACTORY) as factory:
            self.action(confirm=True, select_across="1")
            self.action(confirm=True, _selected_action=[str(self.row.pk), str(self.row.pk)])
            factory.assert_not_called()
        self.state("PENDING")

    def test_10_csrf_required(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.admin)
        with patch(FACTORY) as factory:
            response = client.post(self.url, {"action": "request_test_refund", "_selected_action": str(self.row.pk), "confirm_refund_operation": "yes"})
            self.assertEqual(response.status_code, 403)
            factory.assert_not_called()
        self.state("PENDING")
