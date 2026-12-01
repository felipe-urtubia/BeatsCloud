"""Read-only subscription API tests with isolated synthetic captures."""
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from . import test_paypal_subscription_contract as fixtures
from .models import PaymentOrder, SubscriptionPaymentContract, WebpayTransaction
from .paypal_subscription_activation import activate_paypal_subscription
from .paypal_subscription_persistence import persist_paypal_subscription_contract
from .paypal_subscription_records_api import _serialize
from .subscription_membership import calculate_subscription_expiry


@override_settings(PAYPAL_SANDBOX_ENABLED=False,
    PAYPAL_COMMERCIAL_FULFILLMENT_ENABLED=True,
    PAYPAL_SUBSCRIPTION_ACTIVATION_ENABLED=True)
class PayPalSubscriptionRecordsTests(TestCase):
    subscription = fixtures.PayPalSubscriptionContractTests.subscription
    capture = fixtures.PayPalSubscriptionContractTests.capture

    def setUp(self):
        fixtures.PayPalSubscriptionContractTests.setUp(self)
        self.history = reverse("api_ddpb90_paypal_subscription_history")
        self.receipt = reverse("api_ddpb90_paypal_subscription_receipt", kwargs={"order_id": self.order.public_id})

    def activate(self):
        attempt = self.capture()
        activate_paypal_subscription(buyer_id=self.buyer.pk, attempt_id=attempt.public_id)
        self.order.refresh_from_db()
        return attempt

    def login(self, user=None):
        self.client.force_login(user or self.buyer)

    def test_anonymous_rejected(self):
        for url in (self.history, self.receipt):
            self.assertEqual(self.client.get(url).status_code, 401)

    def test_owner_history_and_receipt_match(self):
        self.activate()
        self.login()
        response = self.client.get(self.history)
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(len(data["results"]), 1)
        receipt = self.client.get(self.receipt)
        self.assertEqual(receipt.status_code, 200)
        self.assertEqual(data["results"][0], receipt.json())
        self.assertEqual(receipt.json()["receipt_id"], "PP-" + str(self.order.public_id))
        self.assertEqual(receipt.json()["amount_clp"], 1190)
        self.assertEqual(receipt.json()["amount_usd"], "1.19")
        self.assertEqual(receipt.json()["receipt_type"], "INTERNAL_PAYMENT_RECORD")

    def test_browser_owner_binding(self):
        self.activate()
        self.login()
        wrong = {"HTTP_X_REPORT_OWNER": str(self.other.pk)}
        right = {"HTTP_X_REPORT_OWNER": str(self.buyer.pk)}
        for url in (self.history, self.receipt):
            self.assertEqual(self.client.get(url, **wrong).status_code, 409)
            response = self.client.get(url, **right)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["owner_id"], str(self.buyer.pk))
        self.assertEqual(self.client.get(self.history, **right).json()["results"][0]["owner_id"], str(self.buyer.pk))

    def test_other_buyer_cannot_read(self):
        self.activate()
        self.login(self.other)
        self.assertEqual(self.client.get(self.history).json()["results"], [])
        self.assertEqual(self.client.get(self.receipt).status_code, 404)

    def test_producer_cannot_read(self):
        self.activate()
        self.login(self.plan.user.user)
        for url in (self.history, self.receipt):
            self.assertEqual(self.client.get(url).status_code, 403)

    def test_prepared_contract_is_not_receipt(self):
        attempt = self.capture()
        persist_paypal_subscription_contract(buyer_id=self.buyer.pk, attempt_id=attempt.public_id)
        self.login()
        self.assertEqual(self.client.get(self.history).json()["results"], [])
        self.assertEqual(self.client.get(self.receipt).status_code, 404)

    def test_sandbox_capture_not_listed(self):
        self.capture(environment="TEST")
        self.login()
        self.assertEqual(self.client.get(self.history).json()["results"], [])
        self.assertEqual(self.client.get(self.receipt).status_code, 404)

    def test_original_terms_preserved(self):
        self.plan.descripcion = "Modified"
        self.plan.duracion_cantidad = 2
        self.plan.save(update_fields=["descripcion", "duracion_cantidad"])
        self.activate()
        self.login()
        contract = self.client.get(self.receipt).json()["contract"]
        self.assertEqual(contract["descripcion"], "Contrato original")
        self.assertEqual(contract["duracion_cantidad"], 1)
        self.assertEqual(contract["beneficios"], ["Acceso original"])

    def test_expiry_boundary(self):
        self.activate()
        start = self.order.commercial_fulfilled_at
        expiry = calculate_subscription_expiry(start, 1, "meses")
        self.assertTrue(_serialize(self.order, start)["within_contract_period"])
        self.assertFalse(_serialize(self.order, expiry)["within_contract_period"])

    def test_receipt_omits_private_evidence(self):
        attempt = self.activate()
        self.login()
        response = self.client.get(self.receipt)
        self.assertEqual(response.status_code, 200)
        body = response.content.decode()
        for value in (attempt.provider_reference, attempt.capture_reference, attempt.merchant_fingerprint):
            self.assertNotIn(value, body)
        self.assertNotIn("artist_policy_acceptance", body)
        self.assertIn("no-store", response.headers["Cache-Control"])

    def test_pagination_and_unexpected_fields(self):
        self.activate()
        self.login()
        self.assertEqual(self.client.get(self.history, {"page": 2}).json()["results"], [])
        for query in ("?page=0", "?page=abc", "?page=1&page=2", "?buyer_id=1", "?page=10001"):
            self.assertEqual(self.client.get(self.history + query).status_code, 400)
        self.assertEqual(self.client.get(self.receipt + "?buyer_id=1").status_code, 400)

    def test_get_does_not_modify_payment_records(self):
        self.activate()
        self.login()
        before = list(PaymentOrder.objects.filter(pk=self.order.pk).values())
        for _ in range(2):
            self.assertEqual(self.client.get(self.receipt).status_code, 200)
            self.assertEqual(self.client.get(self.history).status_code, 200)
        self.assertEqual(before, list(PaymentOrder.objects.filter(pk=self.order.pk).values()))
        self.assertEqual(SubscriptionPaymentContract.objects.count(), 1)
        self.assertFalse(WebpayTransaction.objects.exists())

    def test_reads_with_all_flags_disabled(self):
        self.activate()
        self.login()
        with self.settings(PAYPAL_SANDBOX_ENABLED=False, PAYPAL_COMMERCIAL_FULFILLMENT_ENABLED=False,
            PAYPAL_SUBSCRIPTION_ACTIVATION_ENABLED=False):
            self.assertEqual(self.client.get(self.receipt).status_code, 200)
            self.assertEqual(self.client.get(self.history).status_code, 200)
