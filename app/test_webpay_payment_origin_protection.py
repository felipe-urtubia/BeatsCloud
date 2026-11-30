from uuid import uuid4
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError, transaction
from django.test import TestCase, RequestFactory, override_settings
from transbank.common.integration_type import IntegrationType

from .models import WebpayTransaction
from .webpay_payment_origin import (
    current_payment_origin,
    allows_payment_operation,
    require_payment_operation,
)
from .webpay_reconciliation import (
    reconcile_pending_order,
    reconcile_webpay_return,
    OUTCOME_REVIEW,
    OUTCOME_APPROVED,
)


@override_settings(
    TRANSBANK_INTEGRATION_TYPE=IntegrationType.TEST,
    TRANSBANK_COMMERCE_CODE="merchant-origin-test",
    TRANSBANK_API_KEY="fake-key-only",
)
class WebpayPaymentOriginProtectionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(
            username="origin_protection_test"
        )

    def payment(self, mode=None, fingerprint=None):
        origin_mode, origin_hash = current_payment_origin()

        return WebpayTransaction.objects.create(
            user=self.user,
            buy_order=uuid4().hex,
            session_id=uuid4().hex,
            webpay_token=uuid4().hex,
            amount=1000,
            payment_environment=(
                origin_mode if mode is None else mode
            ),
            payment_merchant_fingerprint=(
                origin_hash if fingerprint is None else fingerprint
            ),
        )

    def test_environment_cannot_change(self):
        payment = self.payment()

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                WebpayTransaction.objects.filter(
                    pk=payment.pk
                ).update(payment_environment="LIVE")

        payment.refresh_from_db()
        self.assertEqual(payment.payment_environment, "TEST")

    def test_merchant_cannot_change(self):
        payment = self.payment()

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                WebpayTransaction.objects.filter(
                    pk=payment.pk
                ).update(payment_merchant_fingerprint="b" * 64)

    def test_unknown_cannot_be_reclassified(self):
        payment = self.payment("UNKNOWN", "")
        mode, fingerprint = current_payment_origin()

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                WebpayTransaction.objects.filter(
                    pk=payment.pk
                ).update(
                    payment_environment=mode,
                    payment_merchant_fingerprint=fingerprint,
                )

    def test_model_save_cannot_change_origin(self):
        payment = self.payment()
        payment.payment_environment = "LIVE"

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                payment.save()

    def test_normal_status_update_allowed(self):
        payment = self.payment()
        payment.status = WebpayTransaction.ESTADO_AUTORIZADO
        payment.save(update_fields=["status"])
        payment.refresh_from_db()

        self.assertEqual(
            payment.status,
            WebpayTransaction.ESTADO_AUTORIZADO,
        )
        self.assertEqual(payment.payment_environment, "TEST")

    def test_matching_origin_allowed(self):
        payment = self.payment()
        self.assertTrue(allows_payment_operation(payment))
        require_payment_operation(payment)

    def test_other_merchant_rejected(self):
        payment = self.payment("TEST", "b" * 64)

        self.assertFalse(allows_payment_operation(payment))

        with self.assertRaises(ValueError):
            require_payment_operation(payment)

    def test_test_payment_rejected_in_live(self):
        payment = self.payment()

        with self.settings(
            TRANSBANK_INTEGRATION_TYPE=IntegrationType.LIVE
        ):
            self.assertFalse(
                allows_payment_operation(
                    payment, allow_legacy_test=True
                )
            )

    def test_unknown_payment_rejected_in_live(self):
        payment = self.payment("UNKNOWN", "")

        with self.settings(
            TRANSBANK_INTEGRATION_TYPE=IntegrationType.LIVE
        ):
            self.assertFalse(
                allows_payment_operation(
                    payment, allow_legacy_test=True
                )
            )

    def test_unknown_test_requires_explicit_compatibility(self):
        payment = self.payment("UNKNOWN", "")

        self.assertFalse(allows_payment_operation(payment))
        self.assertTrue(
            allows_payment_operation(
                payment, allow_legacy_test=True
            )
        )

    def test_return_wrong_merchant_never_contacts_provider(self):
        payment = self.payment("TEST", "b" * 64)

        request = RequestFactory().post(
            "/",
            {"token_ws": payment.webpay_token},
        )

        with patch(
            "app.webpay_reconciliation._new_transaction"
        ) as factory:
            result = reconcile_webpay_return(
                request,
                expected_subscription=False,
            )

        self.assertEqual(result.outcome, OUTCOME_REVIEW)
        factory.assert_not_called()

    def test_pending_wrong_merchant_never_contacts_provider(self):
        payment = self.payment("TEST", "b" * 64)

        with patch(
            "app.webpay_reconciliation._new_transaction"
        ) as factory:
            result = reconcile_pending_order(
                payment.pk,
                user_id=self.user.pk,
            )

        self.assertEqual(result.outcome, OUTCOME_REVIEW)
        factory.assert_not_called()

    def test_matching_return_uses_mock_provider(self):
        payment = self.payment()

        request = RequestFactory().post(
            "/",
            {"token_ws": payment.webpay_token},
        )

        with patch(
            "app.webpay_reconciliation._new_transaction"
        ) as factory:
            factory.return_value.commit.return_value = {
                "buy_order": payment.buy_order,
                "session_id": payment.session_id,
                "amount": 1000,
                "status": "AUTHORIZED",
                "response_code": 0,
            }

            result = reconcile_webpay_return(
                request,
                expected_subscription=False,
            )

        self.assertEqual(result.outcome, OUTCOME_APPROVED)
        factory.return_value.commit.assert_called_once_with(
            payment.webpay_token
        )

    def test_command_blocks_wrong_merchant(self):
        payment = self.payment("TEST", "b" * 64)

        with patch(
            "app.management.commands.consultar_webpay.Transaction"
        ) as factory:
            with self.assertRaises(CommandError):
                call_command(
                    "consultar_webpay",
                    orden=payment.buy_order,
                )

        factory.assert_not_called()
