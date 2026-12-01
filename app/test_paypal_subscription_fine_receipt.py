from django.core.exceptions import ValidationError
from django.test import TransactionTestCase, override_settings
from . import test_paypal_subscription_fine_capture as fixtures
from .paypal_subscription_fine_receipt import paypal_fine_receipt
from .models import PayPalSubscriptionFineCapture

@override_settings(PAYPAL_SANDBOX_ENABLED=False, PAYPAL_COMMERCIAL_FULFILLMENT_ENABLED=True,
    PAYPAL_SUBSCRIPTION_ACTIVATION_ENABLED=True, PAYPAL_SUBSCRIPTION_FINE_RESERVATION_ENABLED=True,
    PAYPAL_SUBSCRIPTION_FINE_QUOTE_ENABLED=True, PAYPAL_SUBSCRIPTION_FINE_CLP_PER_USD="1000",
    PAYPAL_SUBSCRIPTION_FINE_ORDER_ENABLED=True, PAYPAL_SUBSCRIPTION_FINE_CAPTURE_ENABLED=True)
class PayPalFineReceiptTests(TransactionTestCase):
    subscription = fixtures.PayPalSubscriptionFineCaptureTests.subscription
    capture = fixtures.PayPalSubscriptionFineCaptureTests.capture
    activate = fixtures.PayPalSubscriptionFineCaptureTests.activate
    post_report = fixtures.PayPalSubscriptionFineCaptureTests.post_report
    create_report = fixtures.PayPalSubscriptionFineCaptureTests.create_report
    raw_report = fixtures.PayPalSubscriptionFineCaptureTests.raw_report
    policy_order = fixtures.PayPalSubscriptionFineCaptureTests.policy_order
    resolved = fixtures.PayPalSubscriptionFineCaptureTests.resolved
    valid = fixtures.PayPalSubscriptionFineCaptureTests.valid
    register = fixtures.PayPalSubscriptionFineCaptureTests.register
    reserve = fixtures.PayPalSubscriptionFineCaptureTests.reserve
    quote = fixtures.PayPalSubscriptionFineCaptureTests.quote
    verify = fixtures.PayPalSubscriptionFineCaptureTests.verify
    persist = fixtures.PayPalSubscriptionFineCaptureTests.persist
    evidence = fixtures.PayPalSubscriptionFineCaptureTests.evidence
    create = fixtures.PayPalSubscriptionFineCaptureTests.create
    lookup_evidence = fixtures.PayPalSubscriptionFineCaptureTests.lookup_evidence
    capture_evidence = fixtures.PayPalSubscriptionFineCaptureTests.capture_evidence
    run_capture = fixtures.PayPalSubscriptionFineCaptureTests.run_capture
    recover = fixtures.PayPalSubscriptionFineCaptureTests.recover

    def setUp(self):
        fixtures.PayPalSubscriptionFineCaptureTests.setUp(self)

    def receipt(self, payer=None):
        return paypal_fine_receipt(obligation_id=self.intent.reservation.obligation_id,
                                  payer_id=self.payer_id if payer is None else payer)

    def test_confirmed_receipt_private_and_read_only(self):
        self.run_capture()
        before=list(PayPalSubscriptionFineCapture.objects.values())
        with self.settings(PAYPAL_SUBSCRIPTION_FINE_CAPTURE_ENABLED=False, PAYPAL_SUBSCRIPTION_FINE_ORDER_ENABLED=False):
            data=self.receipt()
        self.assertEqual(data["amount_minor"],500)
        self.assertEqual(data["amount_clp"],5000)
        self.assertFalse(data["bank_settlement_verified"])
        self.assertNotIn("capture_reference",data)
        self.assertEqual(before,list(PayPalSubscriptionFineCapture.objects.values()))

    def test_no_receipt_before_confirmation(self):
        with self.assertRaises(ValidationError): self.receipt()

    def test_other_user_denied(self):
        self.run_capture()
        with self.assertRaises(ValidationError): self.receipt(self.buyer.pk)
