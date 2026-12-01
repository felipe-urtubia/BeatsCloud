"""Internal commercial delivery. Disabled by default; no provider calls."""

import re
from uuid import UUID
from decimal import Decimal, ROUND_HALF_UP

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .models import (
    HistorialCompra,
    HistorialVenta,
    Licencia,
    PaymentAttempt,
    PaymentOrder,
    Track,
    Venta,
)
from .payment_orders import PaymentOrderError, _lock_artist
from .payment_checkout_conflicts import require_no_unresolved_webpay
from .license_service import verify_license
from .paypal_license_service import issue_paypal_license


def _valid_reference(value):
    return (
        isinstance(value, str)
        and re.fullmatch(r"[A-Za-z0-9_-]{1,64}", value)
        is not None
    )


def _validate_capture(order, attempt):

    if (
        attempt.order_id != order.pk
        or order.kind != "CART"
        or order.currency != "CLP"
        or attempt.provider != "PAYPAL"
        or attempt.environment != "LIVE"
        or attempt.status != "CAPTURED"
        or attempt.currency != "USD"
        or attempt.amount_minor <= 0
        or not _valid_reference(attempt.provider_reference)
        or not _valid_reference(attempt.capture_reference)
        or attempt.capture_verified_at is None
        or not (
            order.created_at
            <= attempt.capture_verified_at
            <= timezone.now()
        )
    ):
        raise PaymentOrderError(
            "Captura comercial no disponible."
        )

    rate = attempt.exchange_rate_clp_per_usd

    if (
        rate is None
        or not rate.is_finite()
        or not Decimal("1") <= rate <= Decimal("100000")
    ):
        raise PaymentOrderError(
            "Evidencia de conversion no disponible."
        )

    expected_minor = int(
        (
            Decimal(order.amount_clp)
            * 100 / rate
        ).quantize(
            Decimal("1"),
            rounding=ROUND_HALF_UP,
        )
    )

    if expected_minor != attempt.amount_minor:
        raise PaymentOrderError(
            "Importe capturado no coincide con la orden."
        )

    order.clean()


def _validate_delivery(order, attempt, artist):

    purchases = list(
        HistorialCompra.objects.filter(
            payment_attempt=attempt
        ).order_by("track_id")
    )

    sales = list(
        HistorialVenta.objects.filter(
            payment_attempt=attempt
        ).order_by("track_id")
    )

    licenses = list(
        Licencia.objects.filter(
            payment_attempt=attempt
        ).order_by("compra_id")
    )

    expected = {
        row["track_id"]: row
        for row in order.cart_snapshot
    }

    if (
        len(purchases) != len(expected)
        or len(sales) != len(expected)
        or len(licenses) != len(expected)
        or {p.track_id for p in purchases} != set(expected)
        or {s.track_id for s in sales} != set(expected)
        or {l.compra_id for l in licenses}
        != {p.pk for p in purchases}
    ):
        raise PaymentOrderError(
            "Entrega comercial incompleta."
        )

    for purchase in purchases:

        if (
            purchase.usuario_id != artist.pk
            or purchase.origen_adquisicion != "paypal"
        ):
            raise PaymentOrderError(
                "Compra comercial inconsistente."
            )

    for sale in sales:

        if (
            sale.comprador_id != order.buyer_id
            or sale.precio != expected[sale.track_id]["precio"]
        ):
            raise PaymentOrderError(
                "Venta comercial inconsistente."
            )

    if not all(verify_license(item) for item in licenses):
        raise PaymentOrderError(
            "Licencias comerciales no verificables."
        )

    return len(purchases)


def _result(order, attempt, count):

    return {
        "order_id": str(order.public_id),
        "attempt_id": str(attempt.public_id),
        "provider": "PAYPAL",
        "environment": "LIVE",
        "status": "FULFILLED",
        "fulfilled": True,
        "commercial_entitlements_granted": True,
        "purchase_count": count,
        "fulfilled_at": order.commercial_fulfilled_at.isoformat(),
    }


@transaction.atomic
def fulfill_paypal_cart(*, buyer_id, attempt_id):

    if getattr(
        settings,
        "PAYPAL_COMMERCIAL_FULFILLMENT_ENABLED",
        False,
    ) is not True:
        raise PaymentOrderError(
            "Entrega comercial PayPal deshabilitada."
        )

    if not isinstance(attempt_id, UUID):
        raise PaymentOrderError("Intento no disponible.")

    artist = _lock_artist(buyer_id)

    seed = PaymentAttempt.objects.filter(
        public_id=attempt_id,
        order__buyer_id=buyer_id,
    ).first()

    if seed is None:
        raise PaymentOrderError("Intento no disponible.")

    order = PaymentOrder.objects.select_for_update().get(
        pk=seed.order_id,
        buyer_id=buyer_id,
    )

    attempt = PaymentAttempt.objects.select_for_update().get(
        pk=seed.pk,
        order=order,
    )

    _validate_capture(order, attempt)

    if order.status == "FULFILLED":

        if (
            order.commercial_fulfilled_attempt_id != attempt.pk
            or order.commercial_fulfilled_at is None
        ):
            raise PaymentOrderError(
                "Entrega comercial inconsistente."
            )

        count = _validate_delivery(
            order, attempt, artist
        )

        return _result(order, attempt, count)

    if order.status != "REVIEW_REQUIRED":
        raise PaymentOrderError(
            "Orden no disponible para entrega."
        )

    require_no_unresolved_webpay(buyer_id)

    if (
        HistorialCompra.objects.filter(
            payment_attempt=attempt
        ).exists()
        or HistorialVenta.objects.filter(
            payment_attempt=attempt
        ).exists()
        or Licencia.objects.filter(
            payment_attempt=attempt
        ).exists()
    ):
        raise PaymentOrderError(
            "Entrega parcial requiere revision."
        )

    snapshot = order.cart_snapshot

    track_ids = {
        item["track_id"] for item in snapshot
    }

    sale_ids = {
        item["venta_id"] for item in snapshot
    }

    tracks = {
        track.pk: track
        for track in Track.objects.select_for_update()
        .filter(pk__in=track_ids).order_by("pk")
    }

    cart = {
        row.pk: row
        for row in Venta.objects.select_for_update()
        .filter(
            pk__in=sale_ids,
            usuario_id=artist,
            completada=False,
        ).order_by("pk")
    }

    if (
        len(tracks) != len(snapshot)
        or len(cart) != len(snapshot)
    ):
        raise PaymentOrderError(
            "Pedido original no disponible."
        )

    for item in snapshot:

        row = cart[item["venta_id"]]
        track = tracks[item["track_id"]]

        if (
            row.track_id != item["track_id"]
            or row.precio != item["precio"]
            or row.iva != item["iva"]
            or row.precio_total != item["precio"] + item["iva"]
            or track.is_retired
            or track.media_status != "ready"
        ):
            raise PaymentOrderError(
                "Pedido original modificado o no disponible."
            )

    if (
        HistorialCompra.objects.filter(
            usuario=artist,
            track_id__in=track_ids,
        ).exists()
        or HistorialVenta.objects.filter(
            comprador_id=buyer_id,
            track_id__in=track_ids,
        ).exists()
    ):
        raise PaymentOrderError(
            "El pedido contiene productos ya adquiridos."
        )

    for item in snapshot:

        purchase = HistorialCompra.objects.create(
            usuario=artist,
            track_id=item["track_id"],
            origen_adquisicion="paypal",
            payment_attempt=attempt,
        )

        HistorialVenta.objects.create(
            comprador_id=buyer_id,
            track_id=item["track_id"],
            precio=item["precio"],
            payment_attempt=attempt,
        )

        issue_paypal_license(purchase, attempt)

        cart[item["venta_id"]].delete()

    count = _validate_delivery(
        order, attempt, artist
    )

    order.status = "FULFILLED"
    order.commercial_fulfilled_attempt = attempt
    order.commercial_fulfilled_at = timezone.now()

    order.full_clean()

    order.save(update_fields=[
        "status",
        "commercial_fulfilled_attempt",
        "commercial_fulfilled_at",
        "updated_at",
    ])

    return _result(order, attempt, count)
