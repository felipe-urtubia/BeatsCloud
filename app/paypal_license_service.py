"""Provider-specific HMAC licenses for verified commercial PayPal captures."""

import hashlib
import hmac
import json
import re
import secrets

from datetime import timezone as dt_timezone

from django.core.exceptions import (
    ObjectDoesNotExist,
    ValidationError,
)
from django.db import transaction
from django.utils import timezone

from .license_service import LicenseError, _signing_keys
from .models import (
    HistorialCompra,
    HistorialVenta,
    Licencia,
    PaymentAttempt,
    PaymentOrder,
)


VERSION = "D10-PayPal-v1"


def _reference(value):
    return (
        isinstance(value, str)
        and re.fullmatch(r"[A-Za-z0-9_-]{1,64}", value)
        is not None
    )


def _utc(value):
    return value.astimezone(
        dt_timezone.utc
    ).isoformat(timespec="microseconds")


def _validate(compra, attempt, order):

    if (
        compra.origen_adquisicion != "paypal"
        or compra.payment_attempt_id != attempt.pk
        or attempt.order_id != order.pk
        or compra.usuario.user_id != order.buyer_id
        or attempt.provider != "PAYPAL"
        or attempt.environment != "LIVE"
        or attempt.currency != "USD"
        or attempt.status != "CAPTURED"
        or attempt.amount_minor <= 0
        or not _reference(attempt.provider_reference)
        or not _reference(attempt.capture_reference)
        or not re.fullmatch(
            r"[0-9a-f]{64}",
            attempt.merchant_fingerprint,
        )
        or attempt.capture_verified_at is None
        or not (
            order.created_at
            <= attempt.capture_verified_at
            <= timezone.now()
        )
        or order.kind != "CART"
        or order.status not in (
            "REVIEW_REQUIRED", "FULFILLED",
        )
    ):
        raise LicenseError(
            "Captura comercial no verificable."
        )

    order.clean()

    matches = [
        row for row in order.cart_snapshot
        if row["track_id"] == compra.track_id
    ]

    if len(matches) != 1:
        raise LicenseError(
            "Producto no corresponde a la orden."
        )

    if not HistorialVenta.objects.filter(
        payment_attempt_id=attempt.pk,
        comprador_id=order.buyer_id,
        track_id=compra.track_id,
        precio=matches[0]["precio"],
    ).exists():
        raise LicenseError(
            "Venta comercial no registrada."
        )


def _signature(
    compra, attempt, order, code, issued_at, *, key
):

    data = {
        "version": VERSION,
        "license_code": code,
        "purchase_id": compra.pk,
        "buyer_id": order.buyer_id,
        "track_id": compra.track_id,
        "order_id": str(order.public_id),
        "attempt_id": str(attempt.public_id),
        "provider": attempt.provider,
        "environment": attempt.environment,
        "merchant": attempt.merchant_fingerprint,
        "provider_reference": attempt.provider_reference,
        "capture_reference": attempt.capture_reference,
        "capture_verified_at": _utc(
            attempt.capture_verified_at
        ),
        "amount_clp": order.amount_clp,
        "amount_minor": attempt.amount_minor,
        "currency": attempt.currency,
        "cart_snapshot": sorted(
            order.cart_snapshot,
            key=lambda row: row["track_id"],
        ),
        "issued_at": _utc(issued_at),
    }

    message = json.dumps(
        data,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")

    return hmac.new(
        key.encode("utf-8"),
        message,
        hashlib.sha256,
    ).hexdigest()


def verify_paypal_license(license):

    try:

        if (
            license.transaccion_id is not None
            or license.payment_attempt_id is None
        ):
            return False

        compra = license.compra
        attempt = license.payment_attempt
        order = attempt.order

        _validate(compra, attempt, order)

        if license.buy_order != "PP-" + str(order.public_id):
            return False

        if not (
            attempt.capture_verified_at
            <= license.issued_at
            <= timezone.now()
        ):
            return False

        for key in _signing_keys():

            expected = _signature(
                compra,
                attempt,
                order,
                license.license_code,
                license.issued_at,
                key=key,
            )

            if hmac.compare_digest(
                expected, license.verification_hash
            ):
                return True

        return False

    except (
        LicenseError,
        ValidationError,
        ObjectDoesNotExist,
        ValueError,
        TypeError,
        AttributeError,
    ):
        return False


@transaction.atomic
def issue_paypal_license(compra, attempt):

    order = PaymentOrder.objects.select_for_update().get(
        pk=attempt.order_id
    )

    attempt = PaymentAttempt.objects.select_for_update().get(
        pk=attempt.pk,
        order=order,
    )

    compra = (
        HistorialCompra.objects
        .select_related("usuario")
        .select_for_update(of=("self",))
        .get(pk=compra.pk)
    )

    _validate(compra, attempt, order)

    existing = Licencia.objects.filter(
        compra=compra
    ).first()

    if existing is not None:

        if (
            existing.payment_attempt_id != attempt.pk
            or not verify_paypal_license(existing)
        ):
            raise LicenseError(
                "Licencia comercial inconsistente."
            )

        return existing, False

    if order.status != "REVIEW_REQUIRED":
        raise LicenseError(
            "La orden cerrada no permite emitir otra licencia."
        )

    code = "BC-" + secrets.token_hex(12).upper()
    issued_at = timezone.now()

    signature = _signature(
        compra,
        attempt,
        order,
        code,
        issued_at,
        key=_signing_keys()[0],
    )

    license = Licencia.objects.create(
        compra=compra,
        transaccion=None,
        payment_attempt=attempt,
        buy_order="PP-" + str(order.public_id),
        license_code=code,
        verification_hash=signature,
        issued_at=issued_at,
    )

    return license, True
