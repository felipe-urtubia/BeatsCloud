import json
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import Client, TestCase
from django.urls import reverse

from .models import Suscripcion, Usuario, WebpayTransaction


class SubscriptionRecoveryTests(TestCase):

    def setUp(self):

        self.artist = User.objects.create_user(
            username="recovery_artist"
        )

        self.profile = Usuario.objects.create(
            user=self.artist,
            tipo_usu=Usuario.ARTISTA,
        )

        producer = User.objects.create_user(
            username="recovery_producer"
        )

        producer_profile = Usuario.objects.create(
            user=producer,
            tipo_usu=Usuario.PRODUCTOR,
        )

        self.plan = Suscripcion.objects.create(
            user=producer_profile,
            detalle="Plan Recovery",
            precio=15000,
        )

        self.order = WebpayTransaction.objects.create(
            user=self.artist,
            suscripcion=self.plan,
            buy_order="recovery-order",
            session_id="recovery-session",
            amount=15000,
            webpay_token="recovery-token",
        )

        self.client.force_login(self.artist)
        self.url = reverse("api_subscription_recover")
        self.key = "ddpb62:recover:" + str(self.artist.pk)

        cache.delete(self.key)
        self.addCleanup(cache.delete, self.key)

        provider = patch(
            "app.subscription_recovery_api._new_transaction"
        )

        self.provider = provider.start()
        self.addCleanup(provider.stop)

        self.provider.return_value.status.return_value = {
            "status": "AUTHORIZED",
            "response_code": 0,
            "buy_order": self.order.buy_order,
            "session_id": self.order.session_id,
            "amount": 15000,
        }

    def recover(self, identifier=None):

        return self.client.post(
            self.url,
            data=json.dumps({
                "transaction_id": (
                    self.order.pk
                    if identifier is None else identifier
                )
            }),
            content_type="application/json",
            HTTP_X_SUBSCRIPTION_OWNER=str(self.artist.pk),
        )

    def assert_not_delivered(self):

        self.order.refresh_from_db()

        self.assertIsNone(self.order.fulfilled_at)
        self.assertFalse(self.profile.sus.exists())

    def test_authorized_payment_is_delivered(self):

        response = self.recover()

        self.assertEqual(response.status_code, 200)
        self.order.refresh_from_db()

        self.assertEqual(
            self.order.status,
            WebpayTransaction.ESTADO_AUTORIZADO,
        )

        self.assertIsNotNone(self.order.fulfilled_at)
        self.assertTrue(self.profile.sus.filter(pk=self.plan.pk).exists())

        self.provider.return_value.status.assert_called_once_with(
            self.order.webpay_token
        )

        self.provider.return_value.create.assert_not_called()
        self.provider.return_value.commit.assert_not_called()

        self.assertNotIn(
            self.order.webpay_token,
            response.content.decode(),
        )

    def test_authorized_without_delivery_can_recover(self):

        self.order.status = WebpayTransaction.ESTADO_AUTORIZADO
        self.order.save(update_fields=["status"])

        self.assertEqual(self.recover().status_code, 200)

        self.order.refresh_from_db()
        self.assertIsNotNone(self.order.fulfilled_at)

    def test_repeated_recovery_preserves_original_date(self):

        self.assertEqual(self.recover().status_code, 200)

        self.order.refresh_from_db()
        original = self.order.fulfilled_at

        self.assertEqual(self.recover().status_code, 200)

        self.order.refresh_from_db()
        self.assertEqual(self.order.fulfilled_at, original)

        self.provider.return_value.status.assert_called_once()

    def test_other_user_cannot_recover(self):

        other = User.objects.create_user(username="other_recovery")

        Usuario.objects.create(
            user=other,
            tipo_usu=Usuario.ARTISTA,
        )

        self.order.user = other
        self.order.save(update_fields=["user"])

        self.assertEqual(self.recover().status_code, 404)
        self.provider.assert_not_called()

    def test_inconsistent_provider_response_is_rejected(self):

        response = self.provider.return_value.status.return_value

        for field, value in (
            ("amount", 15000.5),
            ("response_code", False),
            ("response_code", 0.5),
            ("buy_order", "other-order"),
            ("session_id", "other-session"),
            ("status", "FAILED"),
        ):
            with self.subTest(field=field, value=value):

                original = response[field]
                response[field] = value

                cache.delete(self.key)

                self.assertEqual(self.recover().status_code, 409)
                self.assert_not_delivered()

                response[field] = original

    def test_archived_order_cannot_recover(self):

        self.order.archived_for_review = True
        self.order.save(update_fields=["archived_for_review"])

        self.assertEqual(self.recover().status_code, 409)
        self.provider.assert_not_called()
        self.assert_not_delivered()

    def test_cancelled_order_cannot_recover(self):

        self.order.status = WebpayTransaction.ESTADO_CANCELADO
        self.order.save(update_fields=["status"])

        self.assertEqual(self.recover().status_code, 409)
        self.provider.assert_not_called()
        self.assert_not_delivered()

    def test_missing_token_cannot_recover(self):

        self.order.webpay_token = ""
        self.order.save(update_fields=["webpay_token"])

        self.assertEqual(self.recover().status_code, 409)
        self.provider.assert_not_called()
        self.assert_not_delivered()

    def test_provider_failure_preserves_payment(self):

        self.provider.return_value.status.side_effect = RuntimeError()

        self.assertEqual(self.recover().status_code, 409)
        self.assert_not_delivered()

        self.assertEqual(
            self.order.status,
            WebpayTransaction.ESTADO_PENDIENTE,
        )

    def test_recovery_rate_limit(self):

        self.provider.return_value.status.side_effect = RuntimeError()

        self.assertEqual(self.recover().status_code, 409)
        self.assertEqual(self.recover().status_code, 429)

        self.provider.return_value.status.assert_called_once()

    def test_csrf_required(self):

        client = Client(enforce_csrf_checks=True)
        client.force_login(self.artist)

        response = client.post(
            self.url,
            data=json.dumps({"transaction_id": self.order.pk}),
            content_type="application/json",
            HTTP_X_SUBSCRIPTION_OWNER=str(self.artist.pk),
        )

        self.assertEqual(response.status_code, 403)
        self.provider.assert_not_called()

    def test_identity_change_rejected(self):

        response = self.client.post(
            self.url,
            data=json.dumps({"transaction_id": self.order.pk}),
            content_type="application/json",
            HTTP_X_SUBSCRIPTION_OWNER="0",
        )

        self.assertEqual(response.status_code, 409)
        self.provider.assert_not_called()

    def test_boolean_transaction_id_rejected(self):

        self.assertEqual(self.recover(True).status_code, 400)
        self.provider.assert_not_called()
