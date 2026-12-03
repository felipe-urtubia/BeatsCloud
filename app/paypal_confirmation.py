"""Sandbox capture and read-only reconciliation. Never fulfills a purchase."""
from uuid import UUID

from django.db import transaction, IntegrityError
from django.utils import timezone

from .models import PaymentAttempt, PaymentOrder
from .payment_orders import _lock_artist, PaymentOrderError
from .paypal_checkout import _client
from .paypal_client import PayPalError, _identifier, usd_value


def _unit(data, attempt, client):
    if not isinstance(data, dict):
        raise PayPalError('Respuesta PayPal invalida.')
    units = data.get('purchase_units')
    if (data.get('id') != attempt.provider_reference or data.get('intent') != 'CAPTURE'
            or not isinstance(units, list) or len(units) != 1 or not isinstance(units[0], dict)):
        raise PayPalError('Identidad PayPal inconsistente.')
    unit = units[0]
    ref = str(attempt.public_id)
    payee, amount = unit.get('payee'), unit.get('amount')
    if (unit.get('reference_id') != ref or unit.get('custom_id') != ref
            or not isinstance(payee, dict) or payee.get('merchant_id') != client.merchant_id
            or not isinstance(amount, dict) or amount.get('currency_code') != 'USD'
            or amount.get('value') != usd_value(attempt.amount_minor)):
        raise PayPalError('Importe o comercio PayPal inconsistente.')
    return unit


def _capture_id(data, attempt, client):
    unit = _unit(data, attempt, client)
    payments = unit.get('payments')
    if data.get('status') != 'COMPLETED' or not isinstance(payments, dict):
        raise PayPalError('Captura PayPal no confirmada.')
    captures = payments.get('captures')
    if (not isinstance(captures, list) or len(captures) != 1
            or not isinstance(captures[0], dict) or payments.get('authorizations') or payments.get('refunds')):
        raise PayPalError('Capturas PayPal inconsistentes.')
    capture = captures[0]
    amount = capture.get('amount')
    if (capture.get('status') != 'COMPLETED' or capture.get('final_capture') is not True
            or not isinstance(amount, dict) or amount.get('currency_code') != 'USD'
            or amount.get('value') != usd_value(attempt.amount_minor)):
        raise PayPalError('Captura PayPal no confirmada.')
    return _identifier(capture.get('id'))


def _locked(buyer_id, attempt_id, client):
    if not isinstance(attempt_id, UUID):
        raise PayPalError('Intento no disponible.')
    try:
        _lock_artist(buyer_id)
    except PaymentOrderError as exc:
        raise PayPalError(str(exc)) from exc
    seed = PaymentAttempt.objects.filter(public_id=attempt_id, order__buyer_id=buyer_id).first()
    if seed is None:
        raise PayPalError('Intento no disponible.')
    order = PaymentOrder.objects.select_for_update().get(pk=seed.order_id, buyer_id=buyer_id)
    attempt = PaymentAttempt.objects.select_for_update().get(pk=seed.pk, order=order)
    if (attempt.provider != 'PAYPAL' or attempt.environment != 'TEST' or attempt.currency != 'USD'
            or attempt.merchant_fingerprint != client.merchant_fingerprint):
        raise PayPalError('Origen PayPal no coincide.')
    _identifier(attempt.provider_reference)
    return order, attempt


@transaction.atomic
def _claim(buyer_id, attempt_id, client, *, recover):
    order, attempt = _locked(buyer_id, attempt_id, client)
    if attempt.status == 'CAPTURED':
        if order.status == 'REVIEW_REQUIRED':
            return attempt, False

        if order.status == 'TEST_COMPLETED':
            now = timezone.now()

            if (
                order.sandbox_completed_attempt_id != attempt.pk
                or attempt.capture_verified_at is None
                or order.sandbox_completed_at is None
                or not _identifier(attempt.capture_reference)
                or not (
                    order.created_at
                    <= attempt.capture_verified_at
                    <= order.sandbox_completed_at
                    <= now
                )
            ):
                raise PayPalError(
                    'Cierre Sandbox inconsistente.'
                )

            return attempt, False
    if recover:
        if attempt.status != 'REVIEW_REQUIRED' or order.status != 'REVIEW_REQUIRED':
            raise PayPalError('Intento no disponible para conciliacion.')
        return attempt, True
    if attempt.status != 'PENDING' or order.status != 'OPEN':
        raise PayPalError('No se puede capturar. Consulta el estado antes de reintentar.')
    attempt.status = 'REVIEW_REQUIRED'
    attempt.save(update_fields=['status', 'updated_at'])
    order.status = 'REVIEW_REQUIRED'
    order.save(update_fields=['status', 'updated_at'])
    return attempt, True


@transaction.atomic
def _finish(buyer_id, attempt_id, client, capture_id):
    order, attempt = _locked(buyer_id, attempt_id, client)
    if order.status != 'REVIEW_REQUIRED':
        raise PayPalError('Orden no disponible para confirmar.')
    if attempt.status == 'CAPTURED':
        if attempt.capture_reference != capture_id:
            raise PayPalError('Captura PayPal inconsistente.')
        return attempt
    if attempt.status != 'REVIEW_REQUIRED':
        raise PayPalError('Intento no disponible para confirmar.')
    attempt.capture_reference = capture_id
    attempt.capture_verified_at = timezone.now()
    attempt.status = 'CAPTURED'
    attempt.save(update_fields=['capture_reference', 'capture_verified_at', 'status', 'updated_at'])
    return attempt


@transaction.atomic
def _restore_unapproved(buyer_id, attempt_id, client):
    # No capture was submitted. The verified order has not been approved yet.
    order, attempt = _locked(buyer_id, attempt_id, client)
    if order.status != 'REVIEW_REQUIRED' or attempt.status != 'REVIEW_REQUIRED':
        raise PayPalError('Intento requiere revision.')
    attempt.status = 'PENDING'
    attempt.save(update_fields=['status', 'updated_at'])
    order.status = 'OPEN'
    order.save(update_fields=['status', 'updated_at'])


def _result(attempt):
    return dict(attempt_id=str(attempt.public_id), status='CAPTURED', environment='TEST',
                currency='USD', amount_minor=attempt.amount_minor, fulfilled=False)


def _run(*, buyer_id, attempt_id, recover):
    if transaction.get_connection().in_atomic_block:
        raise PayPalError('La operacion externa requiere confirmar la reserva primero.')
    with _client() as client:
        attempt, should_query = _claim(buyer_id, attempt_id, client, recover=recover)
        if not should_query:
            return _result(attempt)
        try:
            data = client.get_order(attempt.provider_reference)
            unit = _unit(data, attempt, client)
            status = data.get('status')
            if not recover and status in ('CREATED', 'PAYER_ACTION_REQUIRED') and not unit.get('payments'):
                _restore_unapproved(buyer_id, attempt_id, client)
                raise PayPalError('El comprador aun no aprueba el pago.')
            if not recover and status == 'APPROVED':
                if unit.get('payments'):
                    raise PayPalError('Existen operaciones previas; no se repetira la captura.')
                # Different stable idempotency key from create; max 38 characters.
                client.capture_order(order_id=attempt.provider_reference,
                                     request_id='c-' + str(attempt.public_id))
                data = client.get_order(attempt.provider_reference)
            capture_id = _capture_id(data, attempt, client)
            return _result(_finish(buyer_id, attempt_id, client, capture_id))
        except IntegrityError:
            raise PayPalError('Captura duplicada o inconsistente. Requiere revision.') from None


def confirm_paypal(*, buyer_id, attempt_id):
    """Explicit buyer action. At most one capture call per attempt."""
    return _run(buyer_id=buyer_id, attempt_id=attempt_id, recover=False)


def recover_paypal(*, buyer_id, attempt_id):
    """Only GET; never repeats capture after an uncertain response."""
    return _run(buyer_id=buyer_id, attempt_id=attempt_id, recover=True)

@transaction.atomic
def _cancel_snapshot(buyer_id, order_id, attempt_id, client, expected=None):
    # Lock order matches capture: buyer -> order -> attempt.
    order, attempt = _locked(buyer_id, attempt_id, client)
    if order.public_id != order_id:
        raise PayPalError('La orden no corresponde al intento.')
    if order.status == 'CANCELLED' and attempt.status == 'CANCELLED':
        return order, attempt
    if (order.status != 'OPEN' or attempt.status != 'PENDING'
            or attempt.capture_reference is not None
            or attempt.capture_verified_at is not None
            or order.sandbox_completed_at is not None
            or order.commercial_fulfilled_at is not None):
        raise PayPalError('La orden requiere conciliacion antes de cancelar.')
    if expected is not None:
        actual = (order.updated_at, attempt.updated_at, attempt.provider_reference,
                  attempt.amount_minor, attempt.merchant_fingerprint)
        if actual != expected:
            raise PayPalError('La orden cambio durante la verificacion.')
        attempt.status = 'CANCELLED'
        attempt.save(update_fields=['status', 'updated_at'])
        order.status = 'CANCELLED'
        order.save(update_fields=['status', 'updated_at'])
    return order, attempt


def cancel_pending_paypal(*, buyer_id, public_id, attempt_id):
    """Local TEST cancellation after provider GET; never captures or refunds.

    Do not release an approved, captured, starting or uncertain attempt.
    A concurrent capture must claim REVIEW_REQUIRED under the same locks.
    """
    if not isinstance(public_id, UUID) or transaction.get_connection().in_atomic_block:
        raise PayPalError('Orden no disponible para cancelar.')
    with _client() as client:
        order, attempt = _cancel_snapshot(buyer_id, public_id, attempt_id, client)
        if order.status == 'CANCELLED':
            return order
        snapshot = (order.updated_at, attempt.updated_at, attempt.provider_reference,
                    attempt.amount_minor, attempt.merchant_fingerprint)
        data = client.get_order(attempt.provider_reference)
        unit = _unit(data, attempt, client)
        if (data.get('status') not in ('CREATED', 'PAYER_ACTION_REQUIRED', 'VOIDED')
                or unit.get('payments')):
            raise PayPalError('PayPal no confirma que la orden este sin aprobar.')
        order, _ = _cancel_snapshot(buyer_id, public_id, attempt_id, client, snapshot)
        return order
