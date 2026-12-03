"""Historial privado de contrataciones DDPB-62."""

from decimal import Decimal, InvalidOperation
from itertools import islice

from django.db.models import Q
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET
from django.views.decorators.vary import vary_on_headers

from .models import Usuario, WebpayTransaction
from .subscription_payments_api import _error
from .subscription_payment_records import (
    contract_period,
    contract_snapshot,
)
from .webpay_reconciliation import STATUS_QUERY_WINDOW


def _authorize(request, role):

    if not request.user.is_authenticated:
        return None, _error(
            "authentication_required",
            "Autenticacion requerida.",
            401,
        )

    owner_id = request.user.pk

    if request.headers.get("X-Subscription-Owner") != str(owner_id):
        return None, _error(
            "identity_changed",
            "Confirma la identidad de tu cuenta.",
            409,
        )

    profile = Usuario.objects.filter(
        user_id=owner_id,
        user__is_active=True,
        cuenta_cerrada_en__isnull=True,
        tipo_usu=role,
    ).first()

    if profile is None:
        return None, _error(
            "forbidden",
            "Cuenta no habilitada.",
            403,
        )

    return profile, None


def _integer(value, maximum):

    if (
        not isinstance(value, str)
        or not value
        or len(value) > 19
        or not value.isascii()
        or not value.isdigit()
    ):
        raise ValueError()

    result = int(value)

    if not 1 <= result <= maximum:
        raise ValueError()

    return result


def _validate_query(request, allowed):

    if set(request.GET) - allowed:
        raise ValueError()

    for key in request.GET:
        if len(request.GET.getlist(key)) != 1:
            raise ValueError()


def _pagination(request):

    return (
        _integer(request.GET.get("page", "1"), 1000),
        _integer(request.GET.get("page_size", "20"), 50),
    )


def _invalid_query():

    return _error(
        "invalid_query",
        "Parametros de consulta invalidos.",
    )


def _amount(payment):

    try:
        value = Decimal(str(payment.amount))

        if (
            not value.is_finite()
            or value <= 0
            or value != value.to_integral_value()
        ):
            return None

        return int(value)

    except (ValueError, TypeError, InvalidOperation):
        return None


def _date(value):
    return value.isoformat() if value is not None else None


def _payment_row(payment, now, period=None):

    if period is None:
        period = contract_period(payment, now)

    snapshot = contract_snapshot(payment)

    if payment.archived_for_review:
        state = "review"

    elif period is not None:
        state = "refunded" if period.get("refunded") else ("active" if period["active"] else "expired")

    elif payment.fulfilled_at is not None:
        state = "review"

    elif payment.status == WebpayTransaction.ESTADO_PENDIENTE:
        state = "pending"

    elif payment.status == WebpayTransaction.ESTADO_CANCELADO:
        state = "cancelled"

    else:
        state = "review"

    recoverable = bool(
        not payment.archived_for_review
        and payment.fulfilled_at is None
        and payment.webpay_token
        and payment.timestamp
        and payment.status in (
            WebpayTransaction.ESTADO_PENDIENTE,
            WebpayTransaction.ESTADO_AUTORIZADO,
        )
        and now - STATUS_QUERY_WINDOW <= payment.timestamp <= now
    )

    return {
        "transaction_id": payment.pk,
        "subscription_id": payment.suscripcion_id,
        "reference": payment.buy_order,
        "payment_environment": payment.payment_environment,
        "amount_clp": _amount(payment),
        "state": state,
        "created_at": _date(payment.timestamp),
        "fulfilled_at": _date(payment.fulfilled_at),
        "snapshot": snapshot,
        "snapshot_available": snapshot is not None,
        "can_recover": recoverable,
        "period": {
            "starts_at": _date(period["starts_at"]),
            "expires_at": _date(period["expires_at"]),
            "active": period["active"],
            "duration_count": period["duration_count"],
            "duration_unit": period["duration_unit"],
        } if period is not None else None,
    }


def _page_response(rows, owner_id, page, page_size, key):

    offset = (page - 1) * page_size

    rows = list(islice(
        rows,
        offset,
        offset + page_size + 1,
    ))

    return JsonResponse({
        "owner_id": str(owner_id),
        key: rows[:page_size],
        "page": page,
        "page_size": page_size,
        "has_more": len(rows) > page_size,
    })


@never_cache
@vary_on_headers("Cookie", "X-Subscription-Owner")
@require_GET
def subscription_history_api(request):

    profile, error = _authorize(request, Usuario.ARTISTA)

    if error is not None:
        return error

    try:
        _validate_query(request, {"page", "page_size"})
        page, page_size = _pagination(request)
    except ValueError:
        return _invalid_query()

    payments = WebpayTransaction.objects.filter(
        user_id=profile.user_id,
        suscripcion__isnull=False,
    ).order_by("-timestamp", "-pk")

    now = timezone.now()

    rows = (
        _payment_row(payment, now)
        for payment in payments.iterator(chunk_size=100)
    )

    return _page_response(
        rows,
        profile.user_id,
        page,
        page_size,
        "payments",
    )


@never_cache
@vary_on_headers("Cookie", "X-Subscription-Owner")
@require_GET
def subscription_receipt_api(request):

    profile, error = _authorize(request, Usuario.ARTISTA)

    if error is not None:
        return error

    try:
        _validate_query(request, {"transaction_id"})

        identifier = _integer(
            request.GET.get("transaction_id"),
            2147483647,
        )

    except ValueError:
        return _invalid_query()

    payment = WebpayTransaction.objects.filter(
        pk=identifier,
        user_id=profile.user_id,
        suscripcion__isnull=False,
    ).first()

    if payment is None:
        return _error(
            "payment_not_found",
            "Pago no disponible.",
            404,
        )

    now = timezone.now()
    period = contract_period(payment, now)

    if period is None or _amount(payment) is None:
        return _error(
            "receipt_unavailable",
            "El comprobante requiere una contratacion entregada.",
            409,
        )

    receipt = _payment_row(payment, now, period)

    return JsonResponse({
        "owner_id": str(profile.user_id),
        "receipt_type": "subscription_contract",
        "tax_invoice": False,
        "receipt": receipt,
    })


@never_cache
@vary_on_headers("Cookie", "X-Subscription-Owner")
@require_GET
def subscription_received_api(request):

    profile, error = _authorize(request, Usuario.PRODUCTOR)

    if error is not None:
        return error

    try:
        _validate_query(
            request,
            {"page", "page_size", "status", "q"},
        )

        page, page_size = _pagination(request)

        status = request.GET.get("status", "all")
        search = request.GET.get("q", "").strip()

        if status not in ("all", "active", "expired", "refunded"):
            raise ValueError()

        if len(search) > 100:
            raise ValueError()

    except ValueError:
        return _invalid_query()

    payments = (
        WebpayTransaction.objects.filter(
            suscripcion__user_id=profile.pk,
            status=WebpayTransaction.ESTADO_AUTORIZADO,
            fulfilled_at__isnull=False,
            archived_for_review=False,
        )
        .select_related("user")
        .order_by("-fulfilled_at", "-pk")
    )

    if search:
        payments = payments.filter(
            Q(buy_order__icontains=search)
            | Q(user__username__icontains=search)
            | Q(suscripcion_snapshot__detalle__icontains=search)
        )

    now = timezone.now()

    def rows():

        for payment in payments.iterator(chunk_size=100):

            period = contract_period(payment, now)

            if period is None:
                continue

            if status == "active" and not period["active"]:
                continue

            if status == "expired" and (period["active"] or period.get("refunded")):
                continue

            if status == "refunded" and not period.get("refunded"):
                continue

            row = _payment_row(payment, now, period)

            row["buyer_id"] = str(payment.user_id)
            row["buyer_username"] = payment.user.username

            yield row

    return _page_response(
        rows(),
        profile.user_id,
        page,
        page_size,
        "contracts",
    )
