from unittest.mock import patch
from django.test import Client, TransactionTestCase, override_settings
from django.urls import reverse
from transbank.common.integration_type import IntegrationType
from . import test_subscription_refunds as fixtures

FACTORY = "app.subscription_refund_gateway._new_transaction"


@override_settings(
    SUBSCRIPTION_PENALTY_POLICY=fixtures.POLICY,
    SUBSCRIPTION_REFUND_PROCESSING_ENABLED=True,
    SUBSCRIPTION_REFUND_SDK_LIVE_ENABLED=True,
    SUBSCRIPTION_REFUND_LIVE_APPROVED=True,
    TRANSBANK_INTEGRATION_TYPE=IntegrationType.LIVE,
    TRANSBANK_COMMERCE_CODE="live-admin-fixture",
    TRANSBANK_API_KEY="fake-live-key-only",
    SECURE_SSL_REDIRECT=False,
)
class RefundLiveAdminTests(TransactionTestCase):
    make_report = fixtures.SubscriptionRefundTests.make_report
    register = fixtures.SubscriptionRefundTests.register
    prepare = fixtures.SubscriptionRefundTests.prepare
    state = fixtures.SubscriptionRefundTests.state

    def setUp(self):
        fixtures.SubscriptionRefundTests.setUp(self)
        self.prepare()
        self.url = reverse("admin:app_subscriptionbreachresolution_changelist")
        self.client.force_login(self.admin)

    def action(self, name="request_live_refund", **extra):
        return self.client.post(self.url, {"action": name, "_selected_action": str(self.row.pk), "index": "0", **extra})

    def signed(self, name="request_live_refund"):
        response = self.action(name)
        self.assertEqual(response.status_code, 200)
        return response.context_data["confirmation_token"]

    def confirmed(self, token, name="request_live_refund", **extra):
        return self.action(name, confirm_refund_operation="yes", live_confirmation_token=token, **extra)

    def test_confirmation_shows_amount_not_provider_token(self):
        with patch(FACTORY) as factory:
            response = self.action()
            self.assertContains(response, "15000 CLP")
            self.assertContains(response, "Confirmar operacion LIVE")
            self.assertNotContains(response, self.payment.webpay_token)
            factory.assert_not_called()
        self.state("PENDING")

    def test_disabled_action_hidden_and_denied(self):
        with self.settings(SUBSCRIPTION_REFUND_LIVE_APPROVED=False), patch(FACTORY) as factory:
            self.assertNotContains(self.client.get(self.url), "Solicitar devolucion REAL")
            self.action(confirm_refund_operation="yes")
            factory.assert_not_called()
        self.state("PENDING")

    def test_unsigned_and_tampered_confirmation_denied(self):
        with patch(FACTORY) as factory:
            self.confirmed("")
            self.confirmed(self.signed() + "tampered")
            factory.assert_not_called()
        self.state("PENDING")

    def test_signed_action_cannot_be_changed(self):
        with patch(FACTORY) as factory:
            self.confirmed(self.signed("query_live_refund"))
            factory.assert_not_called()
        self.state("PENDING")

    def test_wrong_merchant_denied(self):
        token = self.signed()
        with self.settings(TRANSBANK_COMMERCE_CODE="other-merchant"), patch(FACTORY) as factory:
            self.confirmed(token)
            factory.assert_not_called()
        self.state("PENDING")

    def test_success_and_replay(self):
        token = self.signed()
        with patch(FACTORY, return_value=self.gateway) as factory:
            self.assertEqual(self.confirmed(token).status_code, 302)
            self.confirmed(token)
            factory.assert_called_once_with()
        self.gateway.refund.assert_called_once_with(self.payment.webpay_token, 15000)
        self.state("CONFIRMED")

    def test_timeout_then_query_only(self):
        self.gateway.refund.side_effect = TimeoutError()
        with patch(FACTORY, return_value=self.gateway):
            self.confirmed(self.signed())
            self.state("REVIEW_REQUIRED")
            self.gateway.status.side_effect = None
            self.gateway.status.return_value = self.after
            self.confirmed(self.signed("query_live_refund"), "query_live_refund")
        self.gateway.refund.assert_called_once()
        self.gateway.commit.assert_not_called()
        self.state("CONFIRMED")

    def test_no_bulk_or_multiple_selection(self):
        token = self.signed()
        with patch(FACTORY) as factory:
            self.confirmed(token, select_across="1")
            self.confirmed(token, _selected_action=[str(self.row.pk)] * 2)
            factory.assert_not_called()
        self.state("PENDING")

    def test_csrf_required(self):
        token = self.signed()
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.admin)
        with patch(FACTORY) as factory:
            response = client.post(self.url, {"action": "request_live_refund", "_selected_action": str(self.row.pk), "confirm_refund_operation": "yes", "live_confirmation_token": token})
            self.assertEqual(response.status_code, 403)
            factory.assert_not_called()
        self.state("PENDING")
