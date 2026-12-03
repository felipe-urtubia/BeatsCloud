"""Offline API contract tests for PayPal Sandbox."""

import json
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from django.test import RequestFactory, SimpleTestCase, override_settings
from django.urls import reverse

from . import paypal_payments_api as api


@override_settings(DEBUG=True, PAYPAL_SANDBOX_ENABLED=True)
class PayPalPaymentsAPITests(SimpleTestCase):

    def setUp(self):
        self.factory = RequestFactory()
        self.order_id = uuid4()
        self.attempt_id = uuid4()

    def request(self, method="POST", data=None, authenticated=True,
                csrf=True, active=True):

        if method == "GET":
            request = self.factory.get("/")
        else:
            request = self.factory.generic(
                method,
                "/",
                json.dumps(data if data is not None else {}),
                content_type="application/json",
            )

        request.user = SimpleNamespace(
            pk=41,
            is_authenticated=authenticated,
            is_active=active,
        )

        # Service tests bypass CSRF explicitly.
        # A separate test verifies the actual CSRF rejection.
        request._dont_enforce_csrf_checks = csrf

        return request

    def payload(self, response):
        return json.loads(response.content)

    def test_availability(self):
        response = api.availability_api(self.request("GET"))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(self.payload(response)["available"])
        self.assertFalse(
            self.payload(response)["fulfillment_available"]
        )

    @override_settings(PAYPAL_SANDBOX_ENABLED=False)
    def test_disabled(self):
        with patch.object(api, "start_paypal") as service:
            response = api.start_api(
                self.request(data={"quote_token": "test"}),
                self.order_id,
            )
        self.assertEqual(response.status_code, 503)
        service.assert_not_called()

    @override_settings(DEBUG=False)
    def test_production_blocked(self):
        with patch.object(api, "confirm_paypal") as service:
            response = api.confirm_api(
                self.request(), self.attempt_id
            )
        self.assertEqual(response.status_code, 503)
        service.assert_not_called()

    def test_anonymous(self):
        response = api.availability_api(
            self.request("GET", authenticated=False)
        )
        self.assertEqual(response.status_code, 401)

    def test_inactive(self):
        response = api.availability_api(
            self.request("GET", active=False)
        )
        self.assertEqual(response.status_code, 403)

    def test_method_rejected(self):
        response = api.confirm_api(
            self.request("GET"), self.attempt_id
        )
        self.assertEqual(response.status_code, 405)
        self.assertEqual(response["Allow"], "POST")

    def test_csrf_required(self):
        with patch.object(api, "confirm_paypal") as service:
            response = api.confirm_api(
                self.request(csrf=False), self.attempt_id
            )
        self.assertEqual(response.status_code, 403)
        service.assert_not_called()

    def test_buyer_cannot_be_overridden(self):
        with patch.object(api, "reserve_cart_order") as service:
            response = api.reserve_order_api(
                self.request(data={
                    "kind": "CART",
                    "expected_amount_clp": 1000,
                    "buyer_id": 99,
                })
            )
        self.assertEqual(response.status_code, 400)
        service.assert_not_called()

    def test_invalid_amount(self):
        with patch.object(api, "reserve_cart_order") as service:
            response = api.reserve_order_api(
                self.request(data={
                    "kind": "CART",
                    "expected_amount_clp": True,
                })
            )
        self.assertEqual(response.status_code, 400)
        service.assert_not_called()

    def test_cart_reservation(self):
        order = SimpleNamespace(
            public_id=self.order_id,
            kind="CART",
            status="OPEN",
            amount_clp=1000,
            currency="CLP",
        )

        with patch.object(
            api, "reserve_cart_order", return_value=order
        ) as service:
            response = api.reserve_order_api(
                self.request(data={
                    "kind": "CART",
                    "expected_amount_clp": 1000,
                })
            )

        self.assertEqual(response.status_code, 201)
        service.assert_called_once_with(
            buyer_id=41, expected_amount_clp=1000
        )

    def test_status_is_buyer_scoped(self):
        with patch.object(api.PaymentOrder.objects, "filter") as query:
            query.return_value.first.return_value = None

            response = api.order_status_api(
                self.request("GET"), self.order_id
            )

        self.assertEqual(response.status_code, 404)
        query.assert_called_once_with(
            public_id=self.order_id, buyer_id=41
        )

    def test_confirm_never_reports_fulfillment(self):
        result = {
            "attempt_id": str(self.attempt_id),
            "status": "CAPTURED",
            "environment": "TEST",
            "currency": "USD",
            "amount_minor": 100,
            "fulfilled": False,
        }

        with patch.object(
            api, "confirm_paypal", return_value=result
        ) as service:
            response = api.confirm_api(
                self.request(), self.attempt_id
            )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(self.payload(response)["fulfilled"])

        service.assert_called_once_with(
            buyer_id=41, attempt_id=self.attempt_id
        )

    def test_recovery_uses_recovery_service(self):
        result = {
            "attempt_id": str(self.attempt_id),
            "status": "CAPTURED",
            "environment": "TEST",
            "currency": "USD",
            "amount_minor": 100,
        }

        with patch.object(
            api, "recover_paypal", return_value=result
        ) as service, patch.object(api, "confirm_paypal") as capture:

            response = api.recover_api(
                self.request(), self.attempt_id
            )

        self.assertEqual(response.status_code, 200)
        service.assert_called_once_with(
            buyer_id=41, attempt_id=self.attempt_id
        )
        capture.assert_not_called()

    def test_no_private_diagnostics_in_response(self):
        error = api.PayPalError(
            "PRIVATE_SECRET",
            diagnostics={"debug_id": "PRIVATE_DEBUG"},
        )

        with patch.object(api, "confirm_paypal", side_effect=error):
            response = api.confirm_api(
                self.request(), self.attempt_id
            )

        self.assertEqual(response.status_code, 409)
        self.assertNotIn(b"PRIVATE", response.content)

    def test_routes_and_transaction_boundary(self):
        self.assertEqual(
            reverse("api_ddpb90_paypal_availability"),
            "/api/payments/paypal/availability/",
        )

        for view in (
            api.start_api,
            api.confirm_api,
            api.recover_api,
        ):
            self.assertIn("default", view._non_atomic_requests)

    def test_cancel_exact_attempt(self):
        order = SimpleNamespace(public_id=self.order_id, kind='CART', status='CANCELLED', amount_clp=1190, currency='CLP')
        with patch.object(api, 'cancel_pending_paypal', return_value=order) as service:
            r = api.cancel_order_api(self.request(data={'attempt_id': str(self.attempt_id)}), self.order_id)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.payload(r)['status'], 'CANCELLED')
        service.assert_called_once_with(buyer_id=41, public_id=self.order_id, attempt_id=self.attempt_id)

    def test_cancel_bad_attempt_and_owner(self):
        with patch.object(api, 'cancel_pending_paypal') as service:
            self.assertEqual(api.cancel_order_api(self.request(data={'attempt_id':'invalid'}), self.order_id).status_code, 400)
            req = self.request(data={'attempt_id':str(self.attempt_id)})
            req.META['HTTP_X_BEATSCLOUD_OWNER'] = '99'
            self.assertEqual(api.cancel_order_api(req, self.order_id).status_code, 403)
            service.assert_not_called()
