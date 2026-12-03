"""Private development-only PayPal Sandbox API."""

import json
from functools import wraps
from uuid import UUID

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect

from .models import PaymentOrder
from .payment_orders import (
    PaymentOrderError,
    reserve_cart_order,
    reserve_subscription_order,
    cancel_unstarted_order,
)
from .paypal_checkout import quote_paypal, start_paypal
from .paypal_confirmation import confirm_paypal, recover_paypal, cancel_pending_paypal
from .paypal_client import PayPalError
from .paypal_sandbox_completion import complete_sandbox_order


class InvalidInput(ValueError):
    pass


def _error(code, status):
    return JsonResponse({"error": code}, status=status)


def _available():
    if getattr(settings, "BEATSCLOUD_ACADEMIC_SANDBOX", False) is True:
        from beatcloud.academic_sandbox_runtime import academic_runtime_ready
        return academic_runtime_ready()
    return (
        settings.DEBUG is True
        and getattr(
            settings, "PAYPAL_SANDBOX_ENABLED", False
        ) is True
    )


def _endpoint(method, *, sandbox=True):
    def decorate(handler):

        @transaction.non_atomic_requests
        @never_cache
        @csrf_protect
        @wraps(handler)
        def view(request, *args, **kwargs):

            if request.method != method:
                response = _error("METHOD_NOT_ALLOWED", 405)
                response["Allow"] = method
                return response

            user = getattr(request, "user", None)

            if user is None or not user.is_authenticated:
                return _error("AUTHENTICATION_REQUIRED", 401)

            if not user.is_active:
                return _error("ACCOUNT_UNAVAILABLE", 403)

            expected_owner = request.headers.get("X-BeatsCloud-Owner")
            if expected_owner is not None and expected_owner != str(user.pk):
                return _error("ACCOUNT_UNAVAILABLE", 403)

            if sandbox and not _available():
                return _error("PAYPAL_SANDBOX_DISABLED", 503)

            try:
                return handler(request, *args, **kwargs)

            except InvalidInput:
                return _error("INVALID_REQUEST", 400)

            except PayPalError:
                return _error("PAYPAL_REQUIRES_REVIEW", 409)

            except (PaymentOrderError, ValidationError, ValueError):
                return _error("ORDER_UNAVAILABLE", 409)

            except IntegrityError:
                return _error("PAYMENT_CONFLICT", 409)

        return view

    return decorate


def _body(request):
    if request.content_type != "application/json":
        raise InvalidInput()

    raw = request.body

    if len(raw) > 16384:
        raise InvalidInput()

    try:
        data = json.loads(raw)
    except (ValueError, UnicodeError):
        raise InvalidInput() from None

    if not isinstance(data, dict):
        raise InvalidInput()

    return data


def _fields(data, required, optional=()):
    required = set(required)
    allowed = required | set(optional)

    if not required <= set(data) or not set(data) <= allowed:
        raise InvalidInput()


def _positive_int(value, maximum):
    if type(value) is not int or not 1 <= value <= maximum:
        raise InvalidInput()

    return value


def _token(value):
    if not isinstance(value, str) or not 1 <= len(value) <= 4096:
        raise InvalidInput()

    return value


def _order_data(order):
    return {
        "order_id": str(order.public_id),
        "kind": order.kind,
        "status": order.status,
        "amount_clp": order.amount_clp,
        "currency": order.currency,
        "environment": "TEST",
        "fulfilled": False,
    }


@_endpoint("GET", sandbox=False)
def availability_api(request):
    return JsonResponse({
        "provider": "PAYPAL",
        "available": _available(),
        "environment": "TEST",
        "fulfillment_available": False,
    })


@_endpoint("POST")
def reserve_order_api(request):
    data = _body(request)
    buyer_id = request.user.pk

    if data.get("kind") == "CART":
        _fields(data, ("kind", "expected_amount_clp"))

        order = reserve_cart_order(
            buyer_id=buyer_id,
            expected_amount_clp=_positive_int(
                data["expected_amount_clp"], 99999999
            ),
        )

    elif data.get("kind") == "SUBSCRIPTION":
        _fields(
            data,
            ("kind", "subscription_id", "quote_token"),
            ("policy_acceptance_digest",),
        )

        digest = data.get("policy_acceptance_digest")

        if digest is not None:
            _token(digest)

        order = reserve_subscription_order(
            buyer_id=buyer_id,
            subscription_id=_positive_int(
                data["subscription_id"], 9223372036854775807
            ),
            quote_token=_token(data["quote_token"]),
            policy_acceptance_digest=digest,
        )

    else:
        raise InvalidInput()

    return JsonResponse(_order_data(order), status=201)


@_endpoint("GET")
def order_status_api(request, order_id):
    order = PaymentOrder.objects.filter(
        public_id=order_id,
        buyer_id=request.user.pk,
    ).first()

    if order is None:
        return _error("ORDER_NOT_FOUND", 404)

    result = _order_data(order)

    result.update({
        "test_completed": order.status == "TEST_COMPLETED",
        "completed_at": (
            order.sandbox_completed_at.isoformat()
            if order.sandbox_completed_at else None
        ),
        "commercial_entitlements_granted": False,
    })

    result["attempts"] = [
        {
            "attempt_id": str(attempt.public_id),
            "provider": attempt.provider,
            "status": attempt.status,
            "currency": attempt.currency,
            "amount_minor": attempt.amount_minor,
            "environment": attempt.environment,
            "fulfilled": False,
        }
        for attempt in order.attempts.filter(
            provider="PAYPAL", environment="TEST"
        ).order_by("pk")
    ]

    return JsonResponse(result)


@_endpoint("POST")
def cancel_order_api(request, order_id):
    data = _body(request)
    _fields(data, (), ('attempt_id',))
    if 'attempt_id' in data:
        raw = data['attempt_id']
        try:
            if not isinstance(raw, str):
                raise ValueError()
            attempt_id = UUID(raw)
            if str(attempt_id) != raw:
                raise ValueError()
        except (ValueError, TypeError, AttributeError):
            raise InvalidInput() from None
        order = cancel_pending_paypal(
            buyer_id=request.user.pk, public_id=order_id, attempt_id=attempt_id,
        )
    else:
        order = cancel_unstarted_order(buyer_id=request.user.pk, public_id=order_id)
    return JsonResponse(_order_data(order))


@_endpoint("POST")
def quote_api(request, order_id):
    _fields(_body(request), ())

    result = quote_paypal(
        buyer_id=request.user.pk,
        public_id=order_id,
    )

    fields = (
        "order", "amount_clp", "amount_minor",
        "currency", "rate", "environment",
        "quote_token", "expires_in",
    )

    return JsonResponse({
        key: result[key] for key in fields
    })


@_endpoint("POST")
def start_api(request, order_id):
    data = _body(request)
    _fields(data, ("quote_token",))

    result = start_paypal(
        buyer_id=request.user.pk,
        public_id=order_id,
        quote_token=_token(data["quote_token"]),
    )

    return JsonResponse({
        key: result[key]
        for key in (
            "attempt_id", "approval_url",
            "amount_minor", "currency", "environment",
        )
    })


def _confirmation_response(result):
    return JsonResponse({
        "attempt_id": result["attempt_id"],
        "status": result["status"],
        "amount_minor": result["amount_minor"],
        "currency": result["currency"],
        "environment": result["environment"],
        "fulfilled": False,
    })


@_endpoint("POST")
def confirm_api(request, attempt_id):
    _fields(_body(request), ())

    return _confirmation_response(
        confirm_paypal(
            buyer_id=request.user.pk,
            attempt_id=attempt_id,
        )
    )


@_endpoint("POST")
def recover_api(request, attempt_id):
    _fields(_body(request), ())

    return _confirmation_response(
        recover_paypal(
            buyer_id=request.user.pk,
            attempt_id=attempt_id,
        )
    )


@_endpoint("POST")
def complete_api(request, attempt_id):
    _fields(_body(request), ())

    result = complete_sandbox_order(
        buyer_id=request.user.pk,
        attempt_id=attempt_id,
    )

    return JsonResponse(result)
