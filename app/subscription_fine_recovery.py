"""Fine recovery in TEST or LIVE; never creates or commits a payment."""
from datetime import timedelta
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from .subscription_fine_confirmation import (
    _locked, _identity, _authorization, _finish, Status, FineStatus,
)
from .subscription_fine_checkout import _enabled, _origin_matches
from .webpay_reconciliation import _new_transaction, STATUS_QUERY_WINDOW

RECHECK_AFTER = timedelta(minutes=15)


@transaction.atomic(durable=True)
def _reserve_query(attempt_id, payer_id, expected_environment):
    row, attempt = _locked(attempt_id, payer_id)
    if attempt.payment_environment != expected_environment:
        raise ValidationError("Entorno de intento incompatible.")
    if attempt.status in (Status.AUTHORIZED, Status.CANCELLED):
        return attempt, False
    if attempt.status not in (Status.PENDING, Status.REVIEW_REQUIRED):
        return attempt, False
    now = timezone.now()
    if now - attempt.updated_at < RECHECK_AFTER:
        return attempt, False
    if attempt.status == Status.PENDING:
        if row.fine_status != FineStatus.PENDING or row.fine_reference or row.fine_confirmed_at:
            raise ValidationError("Estado de penalizacion inconsistente.")
        attempt.status = Status.REVIEW_REQUIRED
        row.fine_status = FineStatus.REVIEW_REQUIRED
        row.save(update_fields=["fine_status", "updated_at"])
    elif row.fine_status != FineStatus.REVIEW_REQUIRED or row.fine_reference or row.fine_confirmed_at:
        raise ValidationError("Estado de penalizacion inconsistente.")
    attempt.save(update_fields=["status", "updated_at"])
    return attempt, now - attempt.created_at <= STATUS_QUERY_WINDOW


def _definitive_failure(response, attempt):
    if not isinstance(response, dict):
        return False
    amount = response.get("amount")
    if type(amount) not in (int, float, Decimal):
        return False
    try:
        value = Decimal(str(amount))
        if not value.is_finite() or value != attempt.amount_clp:
            return False
    except (InvalidOperation, ValueError):
        return False
    return (
        response.get("buy_order") == attempt.buy_order
        and response.get("session_id") == attempt.session_id
        and response.get("status") == "FAILED"
        and type(response.get("response_code")) is int
        and response["response_code"] != 0
        and response.get("authorization_code") in (None, "")
    )


@transaction.atomic(durable=True)
def _cancel(attempt):
    row, current = _locked(attempt.pk, attempt.payer_id)
    if _identity(current) != _identity(attempt):
        raise ValidationError("Identidad del intento modificada.")
    if current.status in (Status.AUTHORIZED, Status.CANCELLED):
        return current.status
    if (current.status != Status.REVIEW_REQUIRED or row.fine_status != FineStatus.REVIEW_REQUIRED
        or row.fine_reference or row.fine_confirmed_at):
        raise ValidationError("Estado del intento modificado.")
    current.status = Status.CANCELLED
    current.save(update_fields=["status", "updated_at"])
    row.fine_status = FineStatus.PENDING
    row.save(update_fields=["fine_status", "updated_at"])
    return current.status


def _reconcile_fine_payment(*, attempt_id, payer_id, expected_environment):
    """Trusted internal caller; status only, with a durable cooldown."""
    _enabled(expected_environment)
    if type(attempt_id) is not int or attempt_id <= 0 or type(payer_id) is not int or payer_id <= 0:
        raise ValidationError("Pago de penalizacion no disponible.")
    attempt, query = _reserve_query(attempt_id, payer_id, expected_environment)
    if not query:
        return attempt.status
    try:
        _enabled(expected_environment)
        if attempt.payment_environment != expected_environment or not _origin_matches(attempt):
            return Status.REVIEW_REQUIRED
        response = _new_transaction().status(attempt.webpay_token)
    except Exception:
        return Status.REVIEW_REQUIRED
    _enabled(expected_environment)
    code = _authorization(response, attempt)
    if code is not None:
        return _finish(attempt, code)
    if _definitive_failure(response, attempt):
        return _cancel(attempt)
    return Status.REVIEW_REQUIRED


def reconcile_test_fine_payment(*, attempt_id, payer_id):
    return _reconcile_fine_payment(attempt_id=attempt_id, payer_id=payer_id,
        expected_environment="TEST")


def reconcile_live_fine_payment(*, attempt_id, payer_id):
    return _reconcile_fine_payment(attempt_id=attempt_id, payer_id=payer_id,
        expected_environment="LIVE")
