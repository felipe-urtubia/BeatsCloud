"""Fine confirmation with separate TEST and LIVE entry points."""
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from .models import (
    SubscriptionBreachDecision, SubscriptionBreachResolution,
    SubscriptionFinePayment, SubscriptionReport, Usuario, WebpayTransaction,
)
from .subscription_breach_obligations import historical_terms
from .subscription_fine_checkout import _enabled, _origin_matches
from .webpay_reconciliation import _new_transaction, STATUS_QUERY_WINDOW

Status = SubscriptionFinePayment.Status
FineStatus = SubscriptionBreachResolution.FineStatus


def _locked(attempt_id, payer_id):
    # Follow report, original payment, resolution, attempt lock order.
    link = SubscriptionFinePayment.objects.filter(pk=attempt_id, payer_id=payer_id).values(
        'resolution_id', 'resolution__report_id', 'resolution__payment_id',
    ).first()
    if link is None:
        raise ValidationError('Pago de penalizacion no disponible.')
    report = SubscriptionReport.objects.select_for_update(of=('self',)).get(pk=link['resolution__report_id'])
    original = WebpayTransaction.objects.select_for_update().get(pk=link['resolution__payment_id'])
    row = SubscriptionBreachResolution.objects.select_for_update().get(pk=link['resolution_id'])
    attempt = SubscriptionFinePayment.objects.select_for_update().get(pk=attempt_id)
    decision = SubscriptionBreachDecision.objects.filter(report=report).first()
    if (attempt.resolution_id != row.pk or attempt.payer_id != payer_id
        or row.report_id != report.pk or row.payment_id != original.pk
        or report.payment_id != original.pk or report.producer.user_id != payer_id
        or report.producer.tipo_usu != Usuario.PRODUCTOR or report.artist.tipo_usu != Usuario.ARTISTA
        or report.status != SubscriptionReport.Status.RESOLVED or decision is None
        or decision.decided_by_id != report.reviewed_by_id or report.reviewed_at is None
        or decision.decided_by_id in (payer_id, report.artist.user_id)
        or row.approved_by_id in (payer_id, report.artist.user_id)
        or not 20 <= len(report.resolution.strip()) <= 2000
        or not 20 <= len(decision.defense_review_note.strip()) <= 2000
        or original.user_id != report.artist.user_id
        or original.suscripcion_id != report.subscription_id
        or report.subscription.user_id != report.producer_id
        or original.status != WebpayTransaction.ESTADO_AUTORIZADO
        or original.archived_for_review or not original.webpay_token
        or not original.fulfilled_at or not original.timestamp <= original.fulfilled_at <= timezone.now()
        or original.amount != row.refund_amount_clp
        or not _origin_matches(original) or not _origin_matches(attempt)):
        raise ValidationError('Pago de penalizacion requiere revision contractual.')
    fine, reference = historical_terms(original, report.producer_id)
    if (row.fine_amount_clp != fine or attempt.amount_clp != fine
        or row.policy_reference != reference or not attempt.webpay_token):
        raise ValidationError('Pago de penalizacion inconsistente.')
    return row, attempt


def _identity(attempt):
    return tuple(getattr(attempt, k) for k in (
        'pk', 'resolution_id', 'payer_id', 'amount_clp', 'payment_environment',
        'payment_merchant_fingerprint', 'buy_order', 'session_id', 'webpay_token',
    ))


def _authorization(response, attempt):
    if not isinstance(response, dict):
        return None
    amount = response.get('amount')
    if type(amount) not in (int, float, Decimal):
        return None
    try:
        number = Decimal(str(amount))
        if not number.is_finite() or number != attempt.amount_clp:
            return None
    except (InvalidOperation, ValueError):
        return None
    code = response.get('authorization_code')
    if (response.get('buy_order') != attempt.buy_order
        or response.get('session_id') != attempt.session_id
        or response.get('status') != 'AUTHORIZED'
        or type(response.get('response_code')) is not int or response['response_code'] != 0
        or not isinstance(code, str) or not 1 <= len(code) <= 64
        or not code.isascii() or not code.isalnum()):
        return None
    return code


@transaction.atomic(durable=True)
def _claim(attempt_id, payer_id, token, expected_environment):
    row, attempt = _locked(attempt_id, payer_id)
    if attempt.payment_environment != expected_environment or token != attempt.webpay_token:
        raise ValidationError('Pago de penalizacion no disponible.')
    if attempt.status == Status.AUTHORIZED:
        if (row.fine_status != FineStatus.CONFIRMED or not row.fine_confirmed_at
            or row.fine_reference != f'webpay-fine:{attempt.pk}'):
            raise ValidationError('Confirmacion inconsistente.')
        return attempt, False
    if attempt.status != Status.PENDING:
        return attempt, False
    if row.fine_status != FineStatus.PENDING or row.fine_reference or row.fine_confirmed_at:
        raise ValidationError('Penalizacion no disponible.')
    # Mark uncertain before the external call; a crash cannot cause a retry.
    attempt.status = Status.REVIEW_REQUIRED
    attempt.save(update_fields=['status', 'updated_at'])
    row.fine_status = FineStatus.REVIEW_REQUIRED
    row.save(update_fields=['fine_status', 'updated_at'])
    return attempt, timezone.now() - attempt.created_at <= STATUS_QUERY_WINDOW


@transaction.atomic(durable=True)
def _finish(attempt, code):
    row, current = _locked(attempt.pk, attempt.payer_id)
    if _identity(current) != _identity(attempt):
        raise ValidationError('Identidad del intento modificada.')
    if current.status == Status.AUTHORIZED:
        return current.status
    if (current.status != Status.REVIEW_REQUIRED or row.fine_status != FineStatus.REVIEW_REQUIRED
        or row.fine_reference or row.fine_confirmed_at):
        raise ValidationError('Estado del intento modificado.')
    if code is None:
        return current.status
    now = timezone.now()
    current.status = Status.AUTHORIZED
    current.provider_authorization_code = code
    current.authorized_at = now
    current.save(update_fields=['status', 'provider_authorization_code', 'authorized_at', 'updated_at'])
    row.fine_status = FineStatus.CONFIRMED
    row.fine_reference = f'webpay-fine:{current.pk}'
    row.fine_confirmed_at = now
    row.save(update_fields=['fine_status', 'fine_reference', 'fine_confirmed_at', 'updated_at'])
    return current.status


def _confirm_fine_payment(*, attempt_id, payer_id, token, expected_environment):
    """Trusted caller only. At most one commit; no automatic cancellation/retry."""
    _enabled(expected_environment)
    if (type(attempt_id) is not int or attempt_id <= 0 or type(payer_id) is not int
        or payer_id <= 0 or not isinstance(token, str) or not 1 <= len(token) <= 255):
        raise ValidationError('Pago de penalizacion no disponible.')
    attempt, should_commit = _claim(attempt_id, payer_id, token, expected_environment)
    if not should_commit:
        return attempt.status
    code = None
    try:
        _enabled(expected_environment)
        if attempt.payment_environment == expected_environment and _origin_matches(attempt):
            code = _authorization(_new_transaction().commit(token), attempt)
    except Exception:
        # Keep durable review state. Do not log provider payload or token.
        pass
    if code is not None:
        _enabled(expected_environment)
    return _finish(attempt, code)


def confirm_test_fine_payment(*, attempt_id, payer_id, token):
    return _confirm_fine_payment(attempt_id=attempt_id, payer_id=payer_id,
        token=token, expected_environment="TEST")


def confirm_live_fine_payment(*, attempt_id, payer_id, token):
    return _confirm_fine_payment(attempt_id=attempt_id, payer_id=payer_id,
        token=token, expected_environment="LIVE")
