"""Utilidades de lectura comercial para DDPB-62."""

from datetime import datetime
from decimal import Decimal, InvalidOperation

from django.utils import timezone

from .models import WebpayTransaction
from .subscription_membership import payment_expiry, is_subscription_refunded


def contract_snapshot(payment):
    """Devuelve condiciones originales verificables, sin inventar datos."""

    snapshot = payment.suscripcion_snapshot

    if not isinstance(snapshot, dict):
        return None

    required = {
        "detalle",
        "descripcion",
        "beneficios",
        "precio",
    }

    if not required.issubset(snapshot):
        return None

    title = snapshot["detalle"]
    description = snapshot["descripcion"]
    benefits = snapshot["beneficios"]
    price = snapshot["precio"]

    if not isinstance(title, str) or not title.strip():
        return None

    if not isinstance(description, str):
        return None

    if not isinstance(benefits, list):
        return None

    if any(not isinstance(item, str) for item in benefits):
        return None

    if type(price) is not int or price <= 0:
        return None

    try:
        amount = Decimal(str(payment.amount))

        if not amount.is_finite() or amount != Decimal(price):
            return None

    except (InvalidOperation, TypeError, ValueError):
        return None

    return {
        "detalle": title,
        "descripcion": description,
        "beneficios": list(benefits),
        "precio": price,
    }


def contract_period(payment, now=None):
    """Calcula la vigencia de una contratacion entregada."""

    now = now if now is not None else timezone.now()

    if not payment.suscripcion_id:
        return None

    if payment.archived_for_review:
        return None

    if payment.status != WebpayTransaction.ESTADO_AUTORIZADO:
        return None

    starts_at = payment.fulfilled_at

    if not isinstance(starts_at, datetime):
        return None

    if not isinstance(now, datetime):
        return None

    if not timezone.is_aware(starts_at):
        return None

    if not timezone.is_aware(now):
        return None

    if starts_at > now:
        return None

    try:
        expires_at = payment_expiry(payment)

    except (ValueError, TypeError, OverflowError):
        return None

    if expires_at <= starts_at:
        return None

    refunded = is_subscription_refunded(payment, now)
    return {
        **({"refunded": True} if refunded else {}),
        "starts_at": starts_at,
        "expires_at": expires_at,
        "active": now < expires_at and not refunded,
        "duration_count": payment.suscripcion_duracion_cantidad,
        "duration_unit": payment.suscripcion_duracion_unidad,
    }
