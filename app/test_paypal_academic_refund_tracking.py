"""Private academic refund tracking for the two contractual parties."""
from unittest.mock import patch
from django.test import TestCase, override_settings
from django.urls import reverse
from . import test_paypal_academic_refund_confirmation as fixture
from .models import AcademicSubscriptionRefundRequest, AcademicSubscriptionRefundConfirmation


@override_settings(SECURE_SSL_REDIRECT=False)
class AcademicRefundTrackingTests(TestCase):
    post = fixture.AcademicRefundConfirmationTests.post
    submit = fixture.AcademicRefundConfirmationTests.submit
    start = fixture.AcademicRefundConfirmationTests.start
    defense = fixture.AcademicRefundConfirmationTests.defense
    assert_status = fixture.AcademicRefundConfirmationTests.assert_status
    resolve = fixture.AcademicRefundConfirmationTests.resolve
    register = fixture.AcademicRefundConfirmationTests.register
    confirm = fixture.AcademicRefundConfirmationTests.confirm

    def setUp(self):
        fixture.AcademicRefundConfirmationTests.setUp(self)
        self.endpoint = reverse("api_ddpb90_academic_refunds")

    def get(self, user, role="artist", page="1", enabled=True, owner=None):
        self.client.force_login(user)
        with patch("app.paypal_academic_refund_tracking.academic_runtime_ready", return_value=enabled):
            return self.client.get(self.endpoint, {"role":role,"page":page}, HTTP_X_REPORT_OWNER=str(user.pk if owner is None else owner))

    def test_pending_and_confirmed_same_record_for_both_parties(self):
        row,_=self.register()
        first=self.get(self.buyer).json()["refunds"][0]
        self.assertEqual(first["status"],"PENDING")
        self.assertIsNone(first["confirmed_at"])
        confirmation,_=self.confirm(row)
        result=self.get(self.buyer); self.assertEqual(result.status_code,200)
        payload=result.json(); self.assertTrue(payload["simulation"]); self.assertEqual(payload["environment"],"TEST")
        record=payload["refunds"][0]
        self.assertEqual(record["status"],"SIMULATED_CONFIRMED")
        self.assertEqual(record["confirmed_at"],confirmation.created_at.isoformat())
        self.assertEqual(record["amount_clp"],row.amount_clp)
        self.assertEqual(record["amount_minor"],row.amount_minor)
        self.assertEqual(record["order_id"],str(self.order.public_id))
        self.assertEqual(self.get(self.producer.user,"producer").json()["refunds"],[record])
        self.assertEqual(set(record), {"request_id","report_id","order_id","title","amount_clp","amount_minor","currency","status","requested_at","confirmed_at"})
        self.assertIn("no-store",result["Cache-Control"])

    def test_owner_role_and_anonymous(self):
        self.register()
        self.client.logout(); self.assertEqual(self.client.get(self.endpoint).status_code,401)
        self.assertEqual(self.get(self.other).json()["refunds"],[])
        self.assertEqual(self.get(self.buyer,"producer").status_code,403)
        self.assertEqual(self.get(self.buyer,owner=self.other.pk).status_code,409)

    def test_disabled_and_read_only(self):
        row,_=self.register(); self.confirm(row)
        self.assertEqual(self.get(self.buyer,enabled=False).json()["refunds"],[])
        self.assertEqual(self.client.post(self.endpoint).status_code,405)
        self.assertEqual(AcademicSubscriptionRefundRequest.objects.count(),1)
        self.assertEqual(AcademicSubscriptionRefundConfirmation.objects.count(),1)

    def test_pagination_and_bad_page(self):
        self.register()
        self.assertFalse(self.get(self.buyer).json()["has_more"])
        self.assertEqual(self.get(self.buyer,page="2").json()["refunds"],[])
        for page in ("0","-1","x","10001"):
            self.assertEqual(self.get(self.buyer,page=page).status_code,400)
