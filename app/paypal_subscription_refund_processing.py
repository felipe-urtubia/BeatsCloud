"""Internal refund orchestration with a trusted, normalized gateway interface.
No HTTP adapter, public endpoint, or membership revocation in this module.
"""
import re
from dataclasses import dataclass
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import connection, transaction
from django.utils import timezone
from .models import PayPalSubscriptionRefundAttempt, PayPalSubscriptionRefundExecution
from .paypal_subscription_refund_reservation import reserve_paypal_subscription_refund


@dataclass(frozen=True)
class Claim:
    execution_id: int
    request_id: str
    capture_reference: str
    merchant_fingerprint: str
    amount_minor: int
    refund_reference: str | None


def _enabled():
    if getattr(settings, "PAYPAL_SUBSCRIPTION_REFUND_PROCESSING_ENABLED", False) is not True:
        raise ValidationError("Procesamiento PayPal deshabilitado.")
    if connection.in_atomic_block or not connection.get_autocommit():
        raise ValidationError("Se requiere una transaccion independiente.")


@transaction.atomic(durable=True)
def _claim(reservation_id, actor_id, reconcile):
    if type(reservation_id) is not int or not 1 <= reservation_id <= 9223372036854775807:
        raise ValidationError("Reserva invalida.")
    seed = PayPalSubscriptionRefundAttempt.objects.filter(pk=reservation_id).first()
    if seed is None:
        raise ValidationError("Reserva no disponible.")
    reservation, created = reserve_paypal_subscription_refund(obligation_id=seed.obligation_id, actor_id=actor_id)
    if created or reservation.pk != seed.pk:
        raise ValidationError("Reserva inconsistente.")
    reservation = PayPalSubscriptionRefundAttempt.objects.select_for_update().get(pk=seed.pk)
    capture = reservation.capture
    row = PayPalSubscriptionRefundExecution.objects.select_for_update().filter(reservation=reservation).first()
    if reconcile:
        if row is None:
            raise ValidationError("No existe ejecucion.")
        if row.status == "CONFIRMED":
            return None, row.status
        if not row.refund_reference:
            return None, "REVIEW_REQUIRED" if row.status == "REVIEW_REQUIRED" else row.status
    else:
        if row is not None:
            return None, row.status
        row = PayPalSubscriptionRefundExecution.objects.create(reservation=reservation)
    return Claim(row.pk, str(reservation.request_id), capture.capture_reference,
                 capture.merchant_fingerprint, reservation.amount_minor, row.refund_reference), row.status


def _valid(response, claim, expected_reference=None):
    # Normalized evidence, not a raw PayPal HTTP payload.
    return (isinstance(response, dict)
            and response.get("environment") == "LIVE"
            and response.get("merchant_fingerprint") == claim.merchant_fingerprint
            and response.get("capture_reference") == claim.capture_reference
            and response.get("currency") == "USD"
            and type(response.get("amount_minor")) is int
            and response["amount_minor"] == claim.amount_minor
            and isinstance(response.get("refund_reference"), str)
            and bool(re.fullmatch(r"[A-Za-z0-9_-]{1,64}", response["refund_reference"]))
            and (expected_reference is None or response["refund_reference"] == expected_reference))


@transaction.atomic(durable=True)
def _finish(claim, reference=None, confirmed=False):
    row = PayPalSubscriptionRefundExecution.objects.select_for_update().get(pk=claim.execution_id)
    if row.status == "CONFIRMED":
        return row.status
    if row.refund_reference is not None and reference is not None and row.refund_reference != reference:
        raise ValidationError("Referencia inconsistente.")
    if confirmed and (not reference or row.refund_reference != reference):
        raise ValidationError("Falta referencia registrada.")
    if reference is not None:
        row.refund_reference = reference
    row.status = "CONFIRMED" if confirmed else "REVIEW_REQUIRED"
    row.confirmed_at = timezone.now() if confirmed else None
    row.save(update_fields=["refund_reference", "status", "confirmed_at", "updated_at"])
    return row.status


def _lookup(claim, gateway, reference):
    confirmed = False
    try:
        _enabled()
        evidence = gateway.lookup(reference)
        confirmed = _valid(evidence, claim, reference) and evidence.get("status") == "COMPLETED"
    except Exception:
        pass
    return _finish(claim, reference, confirmed)


def process_paypal_subscription_refund(*, reservation_id, actor_id, gateway):
    _enabled()
    claim, state = _claim(reservation_id, actor_id, False)
    if claim is None:
        return state
    reference = None
    try:
        _enabled()
        result = gateway.submit(request_id=claim.request_id, capture_reference=claim.capture_reference,
                                amount_minor=claim.amount_minor, merchant_fingerprint=claim.merchant_fingerprint)
        if _valid(result, claim) and result.get("status") in ("PENDING", "COMPLETED"):
            reference = result["refund_reference"]
    except Exception:
        pass
    # Persist reference before independent verification. Never submit again.
    state = _finish(claim, reference)
    if reference is None or state == "CONFIRMED":
        return state
    return _lookup(claim, gateway, reference)


def reconcile_paypal_subscription_refund(*, reservation_id, actor_id, gateway):
    _enabled()
    claim, state = _claim(reservation_id, actor_id, True)
    if claim is None:
        return state
    return _lookup(claim, gateway, claim.refund_reference)
