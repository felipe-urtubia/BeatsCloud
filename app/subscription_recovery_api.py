"""Recuperacion privada de suscripciones mediante status."""

import json

from django.core.cache import cache
from django.core.exceptions import RequestDataTooBig
from django.http import JsonResponse, RawPostDataException
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_POST
from django.views.decorators.vary import vary_on_headers

from .models import WebpayTransaction
from .subscription_payments_api import _artist, _error
from .subscription_payment_requests import _unique_object
from .subscription_fulfillment import fulfill_subscription
from .webpay_reconciliation import (
    STATUS_QUERY_WINDOW,
    _new_transaction,
    _is_authorized,
    _matches_order,
)


def _review():
    return _error(
        "payment_review",
        "El pago requiere revision. No vuelvas a pagar.",
        409,
    )


def _success(order, owner_id):
    return JsonResponse({
        "code": "fulfilled",
        "owner_id": str(owner_id),
        "transaction_id": order.pk,
        "subscription_id": order.suscripcion_id,
        "fulfilled_at": order.fulfilled_at.isoformat(),
    })


@never_cache
@vary_on_headers("Cookie", "X-Subscription-Owner")
@require_POST
@csrf_protect
def subscription_recover_api(request):

    if not request.user.is_authenticated:
        return _error(
            "authentication_required",
            "Autenticacion requerida.",
            401,
        )

    owner_id = request.user.pk

    if request.headers.get("X-Subscription-Owner") != str(owner_id):
        return _error(
            "identity_changed",
            "Confirma la identidad de tu cuenta.",
            409,
        )

    if not request.user.is_active or _artist(owner_id) is None:
        return _error(
            "artist_required",
            "Cuenta no habilitada.",
            403,
        )

    if request.content_type != "application/json":
        return _error(
            "unsupported_media_type",
            "Se requiere JSON.",
            415,
        )

    try:
        raw = request.body

        if len(raw) > 1024:
            return _error(
                "body_too_large",
                "Solicitud demasiado extensa.",
                413,
            )

        data = json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=_unique_object,
        )

        if type(data) is not dict or set(data) != {"transaction_id"}:
            raise ValueError()

        identifier = data["transaction_id"]

        if type(identifier) is not int or not 1 <= identifier <= 2147483647:
            raise ValueError()

    except RequestDataTooBig:
        return _error(
            "body_too_large",
            "Solicitud demasiado extensa.",
            413,
        )

    except (
        ValueError, TypeError, UnicodeError,
        RecursionError, RawPostDataException,
    ):
        return _error(
            "invalid_request",
            "Identificador de transaccion invalido.",
        )

    order = WebpayTransaction.objects.filter(
        pk=identifier,
        user_id=owner_id,
        suscripcion__isnull=False,
    ).first()

    if order is None:
        return _error(
            "payment_not_found",
            "Pago no disponible.",
            404,
        )

    if order.archived_for_review:
        return _review()

    if order.status not in (
        WebpayTransaction.ESTADO_PENDIENTE,
        WebpayTransaction.ESTADO_AUTORIZADO,
    ):
        return _review()

    if order.fulfilled_at is not None:

        if order.status != WebpayTransaction.ESTADO_AUTORIZADO:
            return _review()

        return _success(order, owner_id)

    token = order.webpay_token

    if not token or not order.timestamp:
        return _review()

    if timezone.now() - order.timestamp > STATUS_QUERY_WINDOW:
        return _review()

    # Limite inicial por cuenta.
    key = "ddpb62:recover:" + str(owner_id)

    if not cache.add(key, 1, timeout=10):
        return _error(
            "rate_limited",
            "Espera antes de consultar nuevamente.",
            429,
        )

    try:
        # Nunca ejecutar create() ni commit() aqui.
        response = _new_transaction().status(token)

        if not _is_authorized(response):
            return _review()

        if not _matches_order(order, response):
            return _review()

        delivered = fulfill_subscription(
            order,
            token,
            response,
        )

    except Exception:
        return _review()

    return _success(delivered, owner_id)
