from datetime import timedelta
from io import StringIO
import json
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.management import call_command, CommandError
from django.test import TestCase, override_settings
from django.utils import timezone
from transbank.common.integration_type import IntegrationType

from .models import SubscriptionBreachResolution, SubscriptionFinePayment
from .subscription_economic_reconciliation import reconciliation_page
from . import test_subscription_fine_payment as fixtures
from .test_subscription_breach_obligations import POLICY


@override_settings(SUBSCRIPTION_PENALTY_POLICY=POLICY,
    TRANSBANK_INTEGRATION_TYPE=IntegrationType.TEST,
    TRANSBANK_COMMERCE_CODE="fine-fixture-merchant", TRANSBANK_API_KEY="fake-fixture-key")
class EconomicReconciliationTests(TestCase):
    setUp = fixtures.SubscriptionFinePaymentTests.setUp
    register = fixtures.SubscriptionFinePaymentTests.register
    make_report = fixtures.SubscriptionFinePaymentTests.make_report
    attempt = fixtures.SubscriptionFinePaymentTests.attempt
    create_attempt = fixtures.SubscriptionFinePaymentTests.create_attempt

    def page(self, **kwargs):
        return reconciliation_page(**dict(dict(actor_id=self.admin.pk), **kwargs))

    def entry(self):
        return self.page()["items"][0]

    def test_pending_and_read_only(self):
        row = self.create_attempt(status="PENDING", webpay_token="fixture-token")
        before = self.resolution.updated_at
        with patch("app.subscription_refund_gateway._new_transaction") as refund, patch("app.subscription_fine_recovery._new_transaction") as fine:
            result = self.entry()
            refund.assert_not_called()
            fine.assert_not_called()
        self.assertEqual(result["fine"]["attempt_id"], row.pk)
        self.assertEqual(result["fine"]["reasons"], ["FINE_NOT_CONFIRMED"])
        self.resolution.refresh_from_db()
        self.assertEqual(self.resolution.updated_at, before)
        row.refresh_from_db()
        self.assertEqual(row.status, "PENDING")

    def test_missing_token_manual(self):
        self.create_attempt(status="REVIEW_REQUIRED")
        reasons = self.entry()["fine"]["reasons"]
        self.assertIn("TOKEN_MISSING_MANUAL_REVIEW", reasons)
        self.assertIn("ATTEMPT_OUTCOME_UNCERTAIN", reasons)

    def test_expired_windows(self):
        self.create_attempt(status="PENDING", webpay_token="fixture-token")
        future = timezone.now() + timedelta(days=8)
        with patch("app.subscription_economic_reconciliation.timezone.now", return_value=future):
            result = self.entry()
        for kind in ("fine", "refund"):
            self.assertIn("STATUS_WINDOW_EXPIRED_MANUAL_REVIEW", result[kind]["reasons"])

    def test_wrong_merchant(self):
        with self.settings(TRANSBANK_COMMERCE_CODE="other-merchant"):
            result = self.entry()
        for kind in ("fine", "refund"):
            self.assertIn("ORIGINAL_ORIGIN_NOT_AVAILABLE", result[kind]["reasons"])

    def test_confirmed_without_evidence_flagged(self):
        SubscriptionBreachResolution.objects.filter(pk=self.resolution.pk).update(
            fine_status="CONFIRMED", fine_confirmed_at=timezone.now(), fine_reference="invalid",
            refund_status="CONFIRMED", refund_confirmed_at=timezone.now(), refund_reference="invalid")
        result = self.entry()
        for kind in ("fine", "refund"):
            self.assertIn("CONFIRMATION_EVIDENCE_INVALID", result[kind]["reasons"])

    def test_unauthorized_and_conflicted_actor(self):
        with self.assertRaises(ValidationError):
            self.page(actor_id=self.artist.user_id)
        actor = self.producer.user
        actor.is_staff = actor.is_superuser = True
        actor.save(update_fields=["is_staff", "is_superuser"])
        self.assertEqual(self.page(actor_id=actor.pk)["items"], [])

    def test_pagination_and_bounds(self):
        self.assertEqual(self.page(limit=1)["next_after_id"], None)
        self.assertEqual(self.page(after_id=self.resolution.pk)["items"], [])
        for limit in (0, 101, True):
            with self.assertRaises(ValidationError):
                self.page(limit=limit)

    def test_command_output_no_secrets(self):
        row = self.create_attempt(status="PENDING", webpay_token="fixture-sensitive-token")
        out = StringIO()
        call_command("auditar_operaciones_economicas", actor_id=self.admin.pk, stdout=out)
        data = json.loads(out.getvalue())
        self.assertTrue(data["read_only"])
        for secret in (row.webpay_token, row.session_id, row.buy_order,
                       row.payment_merchant_fingerprint, "fake-fixture-key"):
            self.assertNotIn(secret, out.getvalue())
        with self.assertRaises(CommandError):
            call_command("auditar_operaciones_economicas", actor_id=self.artist.user_id, stdout=StringIO())

    def test_cancelled_attempt_not_active(self):
        self.create_attempt(status="CANCELLED", webpay_token="fixture-cancelled-token")
        self.assertIsNone(self.entry()["fine"]["attempt_id"])
