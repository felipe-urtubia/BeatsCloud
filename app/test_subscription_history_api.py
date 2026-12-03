from datetime import timedelta

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Suscripcion, Usuario, WebpayTransaction


class SubscriptionHistoryApiTests(TestCase):

    def setUp(self):

        self.artist = User.objects.create_user(
            username="history_artist"
        )

        self.producer = User.objects.create_user(
            username="history_producer"
        )

        self.other = User.objects.create_user(
            username="history_other"
        )

        self.other_producer = User.objects.create_user(
            username="history_other_producer"
        )

        for user, role in (
            (self.artist, Usuario.ARTISTA),
            (self.other, Usuario.ARTISTA),
            (self.producer, Usuario.PRODUCTOR),
            (self.other_producer, Usuario.PRODUCTOR),
        ):
            Usuario.objects.create(user=user, tipo_usu=role)

        self.plan = Suscripcion.objects.create(
            user=Usuario.objects.get(user=self.producer),
            detalle="Plan Premium",
            precio=15000,
        )

        self.payment = self.create_payment("history-001")

        self.history = reverse("api_subscription_history")
        self.receipt = reverse("api_subscription_receipt")
        self.received = reverse("api_subscription_received")

        self.client.force_login(self.artist)

    def create_payment(self, reference, **kwargs):

        values = {
            "user": self.artist,
            "suscripcion": self.plan,
            "buy_order": reference,
            "session_id": "private-session",
            "webpay_token": f"private-token-{reference}",
            "amount": 15000,
            "status": WebpayTransaction.ESTADO_AUTORIZADO,
            "fulfilled_at": timezone.now(),
            "suscripcion_duracion_cantidad": 1,
            "suscripcion_duracion_unidad": "meses",
            "suscripcion_snapshot": {
                "detalle": "Plan Premium",
                "descripcion": "Mezcla musical",
                "beneficios": ["Mezcla", "Masterizacion"],
                "precio": 15000,
            },
        }

        values.update(kwargs)

        return WebpayTransaction.objects.create(**values)

    def get(self, url, params=None, owner=None):

        user = owner if owner is not None else self.artist

        return self.client.get(
            url,
            data=params or {},
            HTTP_X_SUBSCRIPTION_OWNER=str(user.pk),
        )

    def login_producer(self):

        self.client.force_login(self.producer)

    def test_payment_environment_is_original_and_private(self):
        for env in ("TEST", "LIVE"):
            payment = self.create_payment(
                "origin-" + env,
                payment_environment=env,
                payment_merchant_fingerprint="a" * 64,
            )
            receipt = self.get(self.receipt, {"transaction_id": payment.pk})
            self.assertEqual(receipt.status_code, 200)
            self.assertEqual(receipt.json()["receipt"]["payment_environment"], env)
            self.assertNotIn("payment_merchant_fingerprint", receipt.json()["receipt"])
        rows = self.get(self.history).json()["payments"]
        self.assertEqual({r["reference"]: r["payment_environment"] for r in rows},
                         {"history-001": "UNKNOWN", "origin-TEST": "TEST", "origin-LIVE": "LIVE"})

    def test_history_is_private(self):

        self.create_payment("history-other", user=self.other)

        response = self.get(self.history)

        self.assertEqual(response.status_code, 200)

        rows = response.json()["payments"]

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["transaction_id"], self.payment.pk)

        content = response.content.decode()

        self.assertNotIn("private-token", content)
        self.assertNotIn("private-session", content)

    def test_receipt_preserves_original_snapshot(self):

        self.plan.detalle = "Plan modificado"
        self.plan.precio = 99999
        self.plan.activo = False

        self.plan.save(update_fields=[
            "detalle", "precio", "activo"
        ])

        response = self.get(
            self.receipt,
            {"transaction_id": self.payment.pk},
        )

        self.assertEqual(response.status_code, 200)

        data = response.json()
        receipt = data["receipt"]

        self.assertFalse(data["tax_invoice"])
        self.assertEqual(receipt["amount_clp"], 15000)
        self.assertEqual(
            receipt["snapshot"]["detalle"],
            "Plan Premium",
        )

        self.assertEqual(
            receipt["snapshot"]["beneficios"],
            ["Mezcla", "Masterizacion"],
        )

    def test_other_artist_cannot_read_receipt(self):

        self.client.force_login(self.other)

        response = self.get(
            self.receipt,
            {"transaction_id": self.payment.pk},
            self.other,
        )

        self.assertEqual(response.status_code, 404)

    def test_pending_payment_has_no_receipt(self):

        self.payment.status = WebpayTransaction.ESTADO_PENDIENTE
        self.payment.fulfilled_at = None
        self.payment.save(update_fields=["status", "fulfilled_at"])

        response = self.get(
            self.receipt,
            {"transaction_id": self.payment.pk},
        )

        self.assertEqual(response.status_code, 409)

    def test_missing_snapshot_is_not_reconstructed(self):

        self.payment.suscripcion_snapshot = {}
        self.payment.save(update_fields=["suscripcion_snapshot"])

        response = self.get(
            self.receipt,
            {"transaction_id": self.payment.pk},
        )

        self.assertEqual(response.status_code, 200)

        row = response.json()["receipt"]

        self.assertIsNone(row["snapshot"])
        self.assertFalse(row["snapshot_available"])
        self.assertIsNotNone(row["period"])

    def test_received_contract_filters(self):

        expired = self.create_payment(
            "history-expired",
            fulfilled_at=timezone.now() - timedelta(days=400),
        )

        self.login_producer()

        for status, identifier in (
            ("active", self.payment.pk),
            ("expired", expired.pk),
        ):
            with self.subTest(status=status):

                response = self.get(
                    self.received,
                    {"status": status},
                    self.producer,
                )

                self.assertEqual(response.status_code, 200)

                rows = response.json()["contracts"]

                self.assertEqual(len(rows), 1)
                self.assertEqual(rows[0]["transaction_id"], identifier)

    def test_received_contracts_are_private(self):

        self.client.force_login(self.other_producer)

        response = self.get(
            self.received,
            owner=self.other_producer,
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["contracts"], [])

    def test_received_search_original_title(self):

        self.plan.detalle = "Nuevo titulo"
        self.plan.save(update_fields=["detalle"])

        self.login_producer()

        response = self.get(
            self.received,
            {"q": "Premium"},
            self.producer,
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()["contracts"]), 1)

    def test_received_excludes_unfulfilled_and_archived(self):

        self.create_payment(
            "history-pending",
            status=WebpayTransaction.ESTADO_PENDIENTE,
            fulfilled_at=None,
        )

        self.create_payment(
            "history-unfulfilled",
            fulfilled_at=None,
        )

        self.create_payment(
            "history-archived",
            archived_for_review=True,
        )

        self.login_producer()

        response = self.get(
            self.received,
            owner=self.producer,
        )

        self.assertEqual(response.status_code, 200)

        rows = response.json()["contracts"]

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["transaction_id"], self.payment.pk)

    def test_role_authentication_and_identity(self):

        self.assertEqual(
            self.get(self.received).status_code,
            403,
        )

        self.assertEqual(
            self.get(self.history, owner=self.other).status_code,
            409,
        )

        self.client.logout()

        self.assertEqual(
            self.get(self.history).status_code,
            401,
        )

    def test_pagination_and_invalid_parameters(self):

        self.create_payment("history-second")

        response = self.get(
            self.history,
            {"page": 1, "page_size": 1},
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["has_more"])
        self.assertEqual(len(response.json()["payments"]), 1)

        response = self.get(
            self.history,
            {"page": 2, "page_size": 1},
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["has_more"])

        for params in (
            {"page": 0},
            {"page_size": 51},
            {"unexpected": "value"},
        ):
            self.assertEqual(
                self.get(self.history, params).status_code,
                400,
            )

    def test_private_cache_and_method_protection(self):

        response = self.get(self.history)

        self.assertEqual(response.status_code, 200)
        self.assertIn("no-store", response["Cache-Control"])
        self.assertIn("private", response["Cache-Control"])

        self.assertEqual(
            self.client.post(self.history).status_code,
            405,
        )

    def test_history_indicates_recoverable_payments(self):

        self.payment.status = WebpayTransaction.ESTADO_PENDIENTE
        self.payment.fulfilled_at = None

        self.payment.save(update_fields=["status", "fulfilled_at"])

        row = self.get(self.history).json()["payments"][0]

        self.assertEqual(row["state"], "pending")
        self.assertTrue(row["can_recover"])

        self.payment.webpay_token = ""
        self.payment.save(update_fields=["webpay_token"])

        row = self.get(self.history).json()["payments"][0]

        self.assertFalse(row["can_recover"])
