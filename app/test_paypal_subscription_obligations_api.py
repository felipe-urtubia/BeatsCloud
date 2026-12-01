import json
from unittest.mock import Mock
from django.contrib.auth.models import AnonymousUser
from django.test import RequestFactory, TransactionTestCase, override_settings
from . import test_paypal_subscription_fine_capture as fixtures
from .models import PayPalSubscriptionBreachObligation, PayPalSubscriptionFineCapture, PayPalSubscriptionRefundExecution
from .paypal_subscription_refund_reservation import reserve_paypal_subscription_refund
from .paypal_subscription_refund_processing import process_paypal_subscription_refund
from .subscription_obligations_api import subscription_obligations_api

@override_settings(PAYPAL_SANDBOX_ENABLED=False, PAYPAL_COMMERCIAL_FULFILLMENT_ENABLED=True,
    PAYPAL_SUBSCRIPTION_ACTIVATION_ENABLED=True, PAYPAL_SUBSCRIPTION_FINE_RESERVATION_ENABLED=True,
    PAYPAL_SUBSCRIPTION_FINE_QUOTE_ENABLED=True, PAYPAL_SUBSCRIPTION_FINE_CLP_PER_USD="1000",
    PAYPAL_SUBSCRIPTION_FINE_ORDER_ENABLED=True, PAYPAL_SUBSCRIPTION_FINE_CAPTURE_ENABLED=True,
    PAYPAL_SUBSCRIPTION_REFUND_RESERVATION_ENABLED=True, PAYPAL_SUBSCRIPTION_REFUND_PROCESSING_ENABLED=True)
class PayPalObligationsAPITests(TransactionTestCase):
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
        self.factory = RequestFactory()

    def call(self, user, query="provider=paypal", owner=None, method="get"):
        request = getattr(self.factory, method)("/obligations/?"+query, HTTP_X_REPORT_OWNER=str(user.pk if owner is None else owner))
        request.user = user
        return subscription_obligations_api(request)

    def items(self, user, query="provider=paypal"):
        response = self.call(user, query)
        self.assertEqual(response.status_code, 200)
        return json.loads(response.content)["obligations"]

    def refund(self, state="COMPLETED"):
        reservation, _ = reserve_paypal_subscription_refund(obligation_id=self.intent.reservation.obligation_id, actor_id=self.staff.pk)
        evidence = dict(environment="LIVE", merchant_fingerprint=reservation.capture.merchant_fingerprint,
            capture_reference=reservation.capture.capture_reference, currency="USD", amount_minor=reservation.amount_minor,
            refund_reference="APIREFUND90", status=state)
        gateway = Mock()
        gateway.submit.return_value = dict(evidence)
        gateway.lookup.return_value = dict(evidence)
        return process_paypal_subscription_refund(reservation_id=reservation.pk, actor_id=self.staff.pk, gateway=gateway)

    def test_legacy_default_unchanged(self):
        self.assertEqual(self.items(self.buyer,""), [])
        self.assertEqual(self.items(self.buyer,"provider=webpay"), [])

    def test_role_isolation_and_pending(self):
        artist = self.items(self.buyer)[0]
        producer = self.items(self.producer.user)[0]
        self.assertEqual(artist["provider"],"PAYPAL")
        self.assertEqual(artist["obligation_id"],producer["obligation_id"])
        self.assertEqual(artist["refund_amount_minor"],119)
        self.assertEqual(artist["refund_status"],"PENDING")
        self.assertIsNone(artist["refund_receipt"])
        self.assertNotIn("fine_amount_clp",artist)
        self.assertNotIn("refund_receipt",producer)
        self.assertEqual(producer["fine_amount_clp"],5000)
        self.assertEqual(producer["fine_status"],"PENDING")

    def test_anonymous_owner_and_method(self):
        self.assertEqual(self.call(AnonymousUser()).status_code,401)
        self.assertEqual(self.call(self.buyer,owner="0").status_code,409)
        self.assertEqual(self.call(self.buyer,method="post").status_code,405)

    def test_other_user_cannot_read(self):
        self.assertEqual(self.items(self.other),[])

    def test_pagination_and_invalid_parameters(self):
        self.assertEqual(self.items(self.buyer,"provider=paypal&page=2"),[])
        for query in ("provider=paypal&provider=webpay","provider=other","provider=paypal&page=0","provider=paypal&owner_id=1","provider=paypal&page=1&page=2"):
            self.assertEqual(self.call(self.buyer,query).status_code,400)

    def test_fine_confirmation_private(self):
        self.run_capture()
        item=self.items(self.producer.user)[0]
        self.assertEqual(item["fine_status"],"CONFIRMED")
        self.assertEqual(item["fine_receipt"]["amount_minor"],500)
        self.assertNotIn("fine_receipt",self.items(self.buyer)[0])
        self.assertNotIn("FINECAPTURE90",json.dumps(item))

    def test_refund_confirmation_private(self):
        self.assertEqual(self.refund(),"CONFIRMED")
        item=self.items(self.buyer)[0]
        self.assertEqual(item["refund_status"],"CONFIRMED")
        self.assertEqual(item["refund_receipt"]["amount_minor"],119)
        self.assertFalse(item["refund_receipt"]["bank_settlement_verified"])
        self.assertNotIn("APIREFUND90",json.dumps(item))
        self.assertNotIn("refund_receipt",self.items(self.producer.user)[0])

    def test_pending_refund_not_confirmed(self):
        self.refund("PENDING")
        item=self.items(self.buyer)[0]
        self.assertNotEqual(item["refund_status"],"CONFIRMED")
        self.assertIsNone(item["refund_receipt"])

    def test_read_with_flags_disabled_no_writes(self):
        self.run_capture()
        self.refund()
        models=(PayPalSubscriptionBreachObligation,PayPalSubscriptionFineCapture,PayPalSubscriptionRefundExecution)
        before=[list(m.objects.values()) for m in models]
        with self.settings(PAYPAL_COMMERCIAL_FULFILLMENT_ENABLED=False,PAYPAL_SUBSCRIPTION_ACTIVATION_ENABLED=False,
            PAYPAL_SUBSCRIPTION_FINE_CAPTURE_ENABLED=False,PAYPAL_SUBSCRIPTION_REFUND_PROCESSING_ENABLED=False):
            self.assertEqual(self.items(self.buyer)[0]["refund_status"],"CONFIRMED")
            self.assertEqual(self.items(self.producer.user)[0]["fine_status"],"CONFIRMED")
        self.assertEqual(before,[list(m.objects.values()) for m in models])
