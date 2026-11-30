from types import SimpleNamespace

from django.test import SimpleTestCase, override_settings
from transbank.common.integration_type import IntegrationType

from .models import WebpayTransaction
from .webpay_payment_origin import (
    current_payment_origin,
    matches_payment_origin,
)


@override_settings(
    TRANSBANK_INTEGRATION_TYPE=IntegrationType.TEST,
    TRANSBANK_COMMERCE_CODE="merchant-example",
    TRANSBANK_API_KEY="fake-key-for-tests",
)
class WebpayPaymentOriginTests(SimpleTestCase):
    def test_test_environment(self):
        mode, fingerprint = current_payment_origin()
        self.assertEqual(mode, "TEST")
        self.assertEqual(len(fingerprint), 64)

    @override_settings(
        TRANSBANK_INTEGRATION_TYPE=IntegrationType.LIVE
    )
    def test_live_environment(self):
        mode, fingerprint = current_payment_origin()
        self.assertEqual(mode, "LIVE")
        self.assertEqual(len(fingerprint), 64)

    def test_different_environments(self):
        test_origin = current_payment_origin()

        with override_settings(
            TRANSBANK_INTEGRATION_TYPE=IntegrationType.LIVE
        ):
            live_origin = current_payment_origin()

        self.assertNotEqual(test_origin[1], live_origin[1])

    def test_different_merchants(self):
        original = current_payment_origin()

        with override_settings(
            TRANSBANK_COMMERCE_CODE="another-merchant"
        ):
            other = current_payment_origin()

        self.assertNotEqual(original[1], other[1])

    def test_key_rotation_preserves_identity(self):
        original = current_payment_origin()

        with override_settings(
            TRANSBANK_API_KEY="another-fake-key"
        ):
            rotated = current_payment_origin()

        self.assertEqual(original, rotated)

    def test_unknown_legacy_payment(self):
        payment = WebpayTransaction()

        self.assertEqual(payment.payment_environment, "UNKNOWN")
        self.assertEqual(payment.payment_merchant_fingerprint, "")
        self.assertFalse(matches_payment_origin(payment))

    def test_matching_payment(self):
        mode, fingerprint = current_payment_origin()

        payment = SimpleNamespace(
            payment_environment=mode,
            payment_merchant_fingerprint=fingerprint,
        )

        self.assertTrue(matches_payment_origin(payment))

    def test_reject_other_merchant(self):
        payment = SimpleNamespace(
            payment_environment="TEST",
            payment_merchant_fingerprint="0" * 64,
        )

        self.assertFalse(matches_payment_origin(payment))

    def test_reject_cross_environment(self):
        mode, fingerprint = current_payment_origin()

        payment = SimpleNamespace(
            payment_environment=mode,
            payment_merchant_fingerprint=fingerprint,
        )

        with override_settings(
            TRANSBANK_INTEGRATION_TYPE=IntegrationType.LIVE
        ):
            self.assertFalse(matches_payment_origin(payment))

    @override_settings(TRANSBANK_COMMERCE_CODE="")
    def test_unconfigured_test_is_unknown(self):
        self.assertEqual(current_payment_origin(), ("UNKNOWN", ""))

    @override_settings(
        TRANSBANK_INTEGRATION_TYPE=IntegrationType.LIVE,
        TRANSBANK_COMMERCE_CODE="",
    )
    def test_live_requires_merchant(self):
        with self.assertRaises(ValueError):
            current_payment_origin()

    @override_settings(
        TRANSBANK_INTEGRATION_TYPE=IntegrationType.LIVE,
        TRANSBANK_API_KEY="",
    )
    def test_live_requires_api_key(self):
        with self.assertRaises(ValueError):
            current_payment_origin()

    @override_settings(TRANSBANK_INTEGRATION_TYPE="INVALID")
    def test_invalid_environment(self):
        with self.assertRaises(ValueError):
            current_payment_origin()
