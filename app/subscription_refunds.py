"""Refund state machine. No HTTP endpoint or live gateway configured here."""
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal, InvalidOperation
from uuid import uuid4

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import connection, transaction
from django.utils import timezone

from .models import SubscriptionBreachResolution, WebpayTransaction
from .subscription_breach_obligations import register_breach_obligations
from .webpay_payment_origin import allows_payment_operation

Status = SubscriptionBreachResolution.RefundStatus
STALE_AFTER = timedelta(minutes=15)
STATUS_QUERY_WINDOW = timedelta(days=7)


@dataclass(frozen=True)
class Claim:
    resolution_id: int
    payment_id: int
    reference: str
    token: str
    order: str
    session: str
    amount: int
    payment_environment: str
    payment_merchant_fingerprint: str
    timestamp: object


def _enabled():
    if getattr(settings, "SUBSCRIPTION_REFUND_PROCESSING_ENABLED", False) is not True:
        raise ValidationError("Procesamiento de devoluciones deshabilitado.")
    if connection.in_atomic_block or not connection.get_autocommit():
        raise ValidationError("La devolucion requiere una transaccion independiente.")


def _mode_allowed(environment):
    if getattr(settings, "SUBSCRIPTION_REFUND_PROCESSING_ENABLED", False) is not True:
        return False
    if environment == "TEST":
        return True
    return (
        environment == "LIVE"
        and getattr(settings, "SUBSCRIPTION_REFUND_SDK_LIVE_ENABLED", False) is True
        and getattr(settings, "SUBSCRIPTION_REFUND_LIVE_APPROVED", False) is True
    )


def _within_window(payment):
    age = timezone.now() - payment.timestamp
    return timedelta(0) <= age < STATUS_QUERY_WINDOW


def _require_origin(payment, expected_environment):
    if (not _mode_allowed(expected_environment)
        or payment.payment_environment != expected_environment
        or not allows_payment_operation(payment)):
        raise ValidationError("Origen comercial no habilitado para devolucion.")
    if not _within_window(payment):
        raise ValidationError("Fuera de ventana de consulta. Requiere revision manual.")


def _amount(value, expected):
    if type(value) not in (int, float, Decimal):
        return False
    try:
        number = Decimal(str(value))
        return number.is_finite() and number == expected
    except (InvalidOperation, ValueError):
        return False


def _identity(response, claim):
    return (
        isinstance(response, dict)
        and response.get("buy_order") == claim.order
        and response.get("session_id") == claim.session
        and _amount(response.get("amount"), claim.amount)
    )


def _authorized(response, claim):
    return (
        _identity(response, claim)
        and response.get("status") == "AUTHORIZED"
        and type(response.get("response_code")) is int
        and response["response_code"] == 0
        and ("balance" not in response or _amount(response["balance"], claim.amount))
    )


def _terminal(response, claim):
    if not _identity(response, claim):
        return None
    state = response.get("status")
    if state == "NULLIFIED" and _amount(response.get("balance"), 0):
        return state
    if state == "REVERSED" and (
        "balance" not in response or _amount(response["balance"], 0)
    ):
        return state
    return None


def _accepted(response, claim):
    if not isinstance(response, dict):
        return None
    if response.get("type") == "REVERSED":
        return "REVERSED"
    if (
        response.get("type") == "NULLIFIED"
        and type(response.get("response_code")) is int
        and response["response_code"] == 0
        and _amount(response.get("nullified_amount"), claim.amount)
        and _amount(response.get("balance"), 0)
        and isinstance(response.get("authorization_code"), str)
        and bool(response["authorization_code"].strip())
    ):
        return "NULLIFIED"
    return None


@transaction.atomic(durable=True)
def _claim(resolution_id, actor_id, *, reconcile=False, expected_environment="TEST"):
    # Reuse the existing validation and lock order: report, payment, resolution.
    report_id = SubscriptionBreachResolution.objects.filter(
        pk=resolution_id
    ).values_list("report_id", flat=True).first()
    if report_id is None:
        raise ValidationError("Resolucion economica no encontrada.")
    existing, created = register_breach_obligations(
        report_id=report_id, approver_id=actor_id
    )
    if created or existing.pk != resolution_id:
        raise ValidationError("Resolucion economica inconsistente.")
    row = SubscriptionBreachResolution.objects.select_for_update().get(pk=resolution_id)
    payment = WebpayTransaction.objects.get(pk=row.payment_id)
    if row.refund_status == Status.CONFIRMED:
        if (not _mode_allowed(expected_environment)
            or payment.payment_environment != expected_environment
            or not allows_payment_operation(payment)):
            raise ValidationError("Origen comercial no habilitado para devolucion.")
        return None, row.refund_status
    _require_origin(payment, expected_environment)
    if (payment.status != WebpayTransaction.ESTADO_AUTORIZADO
        or payment.archived_for_review or not payment.webpay_token
        or not payment.fulfilled_at or payment.fulfilled_at > timezone.now()
        or payment.fulfilled_at < payment.timestamp
        or not payment.buy_order or not payment.session_id
        or not payment.suscripcion_id or payment.amount != row.refund_amount_clp):
        raise ValidationError("Pago no habilitado para devolucion.")
    if reconcile:
        if row.refund_status not in (Status.PROCESSING, Status.REVIEW_REQUIRED):
            return None, row.refund_status
        if row.refund_status == Status.PROCESSING and row.updated_at > timezone.now() - STALE_AFTER:
            return None, row.refund_status
        if not row.refund_reference.startswith("attempt:"):
            raise ValidationError("Falta referencia interna del intento.")
    else:
        if row.refund_status != Status.PENDING:
            return None, row.refund_status
        if row.refund_reference or row.refund_confirmed_at:
            raise ValidationError("Existe evidencia previa. Requiere revision.")
        row.refund_reference = f"attempt:{uuid4().hex}:actor:{actor_id}"
        row.refund_status = Status.PROCESSING
        row.save(update_fields=["refund_reference", "refund_status", "updated_at"])
    return Claim(row.pk, payment.pk, row.refund_reference, payment.webpay_token,
                 payment.buy_order, payment.session_id, row.refund_amount_clp,
                 payment.payment_environment,
                 payment.payment_merchant_fingerprint, payment.timestamp), row.refund_status


@transaction.atomic(durable=True)
def _finish(claim, *, terminal=None, reconciler_id=None):
    # Do not overwrite confirmation if another worker already reconciled.
    payment = WebpayTransaction.objects.select_for_update().get(pk=claim.payment_id)
    row = SubscriptionBreachResolution.objects.select_for_update().get(pk=claim.resolution_id)
    if row.refund_status == Status.CONFIRMED:
        return row.refund_status
    if row.refund_reference != claim.reference or row.payment_id != payment.pk:
        raise ValidationError("Identidad del intento modificada.")
    if row.refund_status not in (Status.PROCESSING, Status.REVIEW_REQUIRED):
        raise ValidationError("Estado del intento modificado.")
    if (payment.webpay_token != claim.token or payment.buy_order != claim.order
        or payment.session_id != claim.session or payment.amount != claim.amount
        or row.refund_amount_clp != claim.amount
        or payment.payment_environment != claim.payment_environment
        or payment.payment_merchant_fingerprint != claim.payment_merchant_fingerprint
        or payment.timestamp != claim.timestamp
        or not _mode_allowed(claim.payment_environment)
        or not _within_window(payment)
        or not allows_payment_operation(payment)
        or payment.archived_for_review
        or payment.status != WebpayTransaction.ESTADO_AUTORIZADO):
        terminal = None
    if terminal in ("NULLIFIED", "REVERSED"):
        row.refund_status = Status.CONFIRMED
        # Internal correlation only, not a bank receipt or token.
        suffix = f":{terminal}"
        if reconciler_id is not None:
            suffix += f":review:{reconciler_id}"
        row.refund_reference = claim.reference + suffix
        row.refund_confirmed_at = timezone.now()
    else:
        row.refund_status = Status.REVIEW_REQUIRED
    row.save(update_fields=["refund_status", "refund_reference", "refund_confirmed_at", "updated_at"])
    return row.refund_status


def process_refund(*, resolution_id, actor_id, gateway, expected_environment="TEST"):
    """One attempt only; gateway supplied by trusted server code, never the client."""
    _enabled()
    claim, state = _claim(resolution_id, actor_id, expected_environment=expected_environment)
    if claim is None:
        return state
    terminal = None
    try:
        # No network call while holding a database transaction.
        _require_origin(claim, expected_environment)
        before = gateway.status(claim.token)
        if _authorized(before, claim):
            _require_origin(claim, expected_environment)
            response = gateway.refund(claim.token, claim.amount)
            accepted = _accepted(response, claim)
            if accepted:
                _require_origin(claim, expected_environment)
                after = gateway.status(claim.token)
                if _terminal(after, claim) == accepted:
                    terminal = accepted
    except Exception:
        # Unknown outcome: never reissue refund automatically.
        # Never persist raw provider responses, errors, tokens or card data.
        terminal = None
    return _finish(claim, terminal=terminal)


def reconcile_refund(*, resolution_id, actor_id, gateway, expected_environment="TEST"):
    """Read-only provider operation. Never invokes refund."""
    _enabled()
    claim, state = _claim(resolution_id, actor_id, reconcile=True, expected_environment=expected_environment)
    if claim is None:
        return state
    try:
        _require_origin(claim, expected_environment)
        terminal = _terminal(gateway.status(claim.token), claim)
    except Exception:
        terminal = None
    return _finish(claim, terminal=terminal, reconciler_id=actor_id)
