"""Private read-only PayPal subscription history and internal payment receipt."""
from django.db.models import F
from django.http import JsonResponse
from django.utils import timezone

from .models import PaymentOrder, Usuario
from .paypal_payments_api import _endpoint, _error, InvalidInput
from .paypal_subscription_contract import subscription_contract_terms
from .subscription_membership import calculate_subscription_expiry, paypal_refund_confirmed_at

PAGE_SIZE = 50


def _artist_allowed(user_id):
    return Usuario.objects.filter(
        user_id=user_id, user__is_active=True,
        tipo_usu=Usuario.ARTISTA, cuenta_cerrada_en__isnull=True,
    ).exists()


def _orders(buyer_id, now):
    return PaymentOrder.objects.filter(
        buyer_id=buyer_id, kind="SUBSCRIPTION", status="FULFILLED",
        subscription__isnull=False, currency="CLP",
        commercial_fulfilled_at__lte=now,
        commercial_fulfilled_attempt__order_id=F("pk"),
        commercial_fulfilled_attempt__provider="PAYPAL",
        commercial_fulfilled_attempt__environment="LIVE",
        commercial_fulfilled_attempt__currency="USD",
        commercial_fulfilled_attempt__status="CAPTURED",
        commercial_fulfilled_attempt__exchange_rate_clp_per_usd__isnull=False,
        commercial_fulfilled_attempt__capture_verified_at__gte=F("created_at"),
        commercial_fulfilled_attempt__capture_verified_at__lte=F("commercial_fulfilled_at"),
        prepared_subscription_contract__attempt_id=F("commercial_fulfilled_attempt_id"),
        prepared_subscription_contract__prepared_at__lte=F("commercial_fulfilled_at"),
    ).select_related("commercial_fulfilled_attempt").order_by("-commercial_fulfilled_at", "-pk")


def _serialize(order, now):
    attempt = order.commercial_fulfilled_attempt
    start = order.commercial_fulfilled_at
    terms = subscription_contract_terms(order, start)
    snapshot = terms["contract"]
    expiry = calculate_subscription_expiry(start, snapshot["duracion_cantidad"], snapshot["duracion_unidad"])
    refunded_at = paypal_refund_confirmed_at(order, now)
    whole, cents = divmod(attempt.amount_minor, 100)
    # Explicit allowlist: never include provider credentials, external references,
    # fingerprints, or raw policy-acceptance data in the receipt.
    return {
        "owner_id": str(order.buyer_id),
        "order_id": str(order.public_id),
        "receipt_id": "PP-" + str(order.public_id),
        "receipt_type": "INTERNAL_PAYMENT_RECORD",
        "subscription_id": order.subscription_id,
        "provider": "PAYPAL", "environment": "LIVE", "status": "FULFILLED",
        "amount_clp": order.amount_clp, "amount_minor": attempt.amount_minor,
        "amount_usd": f"{whole}.{cents:02d}", "currency": "USD",
        "exchange_rate_clp_per_usd": str(attempt.exchange_rate_clp_per_usd),
        "captured_at": attempt.capture_verified_at.isoformat(),
        "starts_at": start.isoformat(), "expires_at": expiry.isoformat(),
        "within_contract_period": start <= now < expiry,
        "refund_confirmed": refunded_at is not None,
        "refund_confirmed_at": refunded_at.isoformat() if refunded_at else None,
        "contract_eligible": start <= now < expiry and refunded_at is None,
        "contract": {key: snapshot[key] for key in (
            "detalle", "descripcion", "beneficios", "precio",
            "duracion_cantidad", "duracion_unidad",
        )},
    }


@_endpoint("GET", sandbox=False)
def history_api(request):
    expected_owner = request.headers.get("X-Report-Owner")
    if expected_owner is not None and expected_owner != str(request.user.pk):
        return _error("ACCOUNT_CHANGED", 409)
    if not _artist_allowed(request.user.pk):
        return _error("ACCOUNT_UNAVAILABLE", 403)
    if set(request.GET) - {"page"} or len(request.GET.getlist("page")) > 1:
        raise InvalidInput()
    raw = request.GET.get("page", "1")
    if not raw.isascii() or not raw.isdecimal() or len(raw) > 5:
        raise InvalidInput()
    page = int(raw)
    if not 1 <= page <= 10000:
        raise InvalidInput()
    now = timezone.now()
    start = (page - 1) * PAGE_SIZE
    rows = list(_orders(request.user.pk, now)[start:start + PAGE_SIZE + 1])
    return JsonResponse({"owner_id": str(request.user.pk), "provider": "PAYPAL", "page": page,
        "page_size": PAGE_SIZE, "has_next": len(rows) > PAGE_SIZE,
        "results": [_serialize(row, now) for row in rows[:PAGE_SIZE]]})


@_endpoint("GET", sandbox=False)
def receipt_api(request, order_id):
    expected_owner = request.headers.get("X-Report-Owner")
    if expected_owner is not None and expected_owner != str(request.user.pk):
        return _error("ACCOUNT_CHANGED", 409)
    if not _artist_allowed(request.user.pk):
        return _error("ACCOUNT_UNAVAILABLE", 403)
    if request.GET:
        raise InvalidInput()
    now = timezone.now()
    order = _orders(request.user.pk, now).filter(public_id=order_id).first()
    if order is None:
        return _error("ORDER_NOT_FOUND", 404)
    return JsonResponse(_serialize(order, now))
