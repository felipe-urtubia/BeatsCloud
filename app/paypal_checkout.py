"""Sandbox PayPal start. Reserve durably before HTTP; no capture or delivery."""
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from urllib.parse import urlsplit, parse_qs
from uuid import UUID

from django.conf import settings
from django.core import signing
from django.db import transaction, IntegrityError

from .models import PaymentOrder, PaymentAttempt
from .payment_orders import _lock_artist, PaymentOrderError
from .payment_checkout_conflicts import require_no_unresolved_webpay, CheckoutConflict
from .paypal_client import PayPalError, PayPalSandboxClient, usd_value, _identifier, _return_url

SALT = 'beatscloud.paypal.sandbox.quote.v1'
QUOTE_AGE = 300


def _enabled():
    if getattr(settings, "BEATSCLOUD_ACADEMIC_SANDBOX", False) is True:
        from beatcloud.academic_sandbox_runtime import academic_runtime_ready
        if not academic_runtime_ready():
            raise PayPalError("PayPal Sandbox academico deshabilitado.")
        return
    if getattr(settings, 'PAYPAL_SANDBOX_ENABLED', False) is not True:
        raise PayPalError('PayPal Sandbox deshabilitado.')


def _rate():
    raw = getattr(settings, 'PAYPAL_SANDBOX_CLP_PER_USD', None)
    if not isinstance(raw, str) or len(raw) > 20:
        raise PayPalError('Tasa de prueba no configurada.')
    try:
        rate = Decimal(raw)
        if not rate.is_finite() or not Decimal('1') <= rate <= Decimal('100000') or rate.as_tuple().exponent < -6:
            raise ValueError()
    except (InvalidOperation, ValueError):
        raise PayPalError('Tasa de prueba invalida.') from None
    return rate


def _terms(order, client):
    rate = _rate()
    cents = int((Decimal(order.amount_clp) * 100 / rate).quantize(Decimal('1'), rounding=ROUND_HALF_UP))
    usd_value(cents)
    return dict(order=str(order.public_id), buyer=order.buyer_id, amount_clp=order.amount_clp,
                amount_minor=cents, currency='USD', rate=str(rate), environment='TEST',
                merchant=client.merchant_fingerprint)


def _owned(buyer_id, public_id):
    if not isinstance(public_id, UUID):
        raise PayPalError('Orden no disponible.')
    try:
        _lock_artist(buyer_id)
        require_no_unresolved_webpay(buyer_id)
    except (PaymentOrderError, CheckoutConflict) as exc:
        raise PayPalError(str(exc)) from exc
    order = PaymentOrder.objects.select_for_update().filter(buyer_id=buyer_id, public_id=public_id).first()
    if order is None or order.status != PaymentOrder.Status.OPEN or order.attempts.exists():
        raise PayPalError('Orden no disponible para iniciar.')
    return order


def _client():
    _enabled()
    return PayPalSandboxClient(client_id=getattr(settings, 'PAYPAL_SANDBOX_CLIENT_ID', None),
        client_secret=getattr(settings, 'PAYPAL_SANDBOX_CLIENT_SECRET', None),
        merchant_id=getattr(settings, 'PAYPAL_SANDBOX_MERCHANT_ID', None))


@transaction.atomic
def quote_paypal(*, buyer_id, public_id):
    order = _owned(buyer_id, public_id)
    with _client() as client:
        terms = _terms(order, client)
    token = signing.dumps(terms, salt=SALT)
    return {**terms, 'quote_token': token, 'expires_in': QUOTE_AGE}


@transaction.atomic
def _reserve(*, buyer_id, public_id, quote_token, client):
    order = _owned(buyer_id, public_id)
    if not isinstance(quote_token, str) or not 1 <= len(quote_token) <= 4096:
        raise PayPalError('Cotizacion invalida.')
    try:
        signed = signing.loads(quote_token, salt=SALT, max_age=QUOTE_AGE)
    except (signing.BadSignature, ValueError, TypeError):
        raise PayPalError('Cotizacion invalida o vencida.') from None
    terms = _terms(order, client)
    if signed != terms:
        raise PayPalError('Cotizacion cambio. Confirma nuevamente.')
    return PaymentAttempt.objects.create(order=order, provider='PAYPAL', environment='TEST',
        merchant_fingerprint=client.merchant_fingerprint, currency='USD', amount_minor=terms['amount_minor'],
        exchange_rate_clp_per_usd=Decimal(terms['rate']))


def _approval(data, order_id):
    if data.get('status') not in ('CREATED', 'PAYER_ACTION_REQUIRED'):
        raise PayPalError('Estado inicial PayPal no confirmado.')
    links = data.get('links')
    if not isinstance(links, list):
        raise PayPalError('Enlace PayPal no disponible.')
    matches = [link for link in links if isinstance(link, dict) and link.get('rel') in ('approve', 'payer-action')]
    if len(matches) != 1 or matches[0].get('method') != 'GET':
        raise PayPalError('Enlace PayPal ambiguo.')
    href = _return_url(matches[0].get('href'))
    url = urlsplit(href)
    if url.hostname not in ('www.sandbox.paypal.com', 'sandbox.paypal.com') or url.path != '/checkoutnow' or parse_qs(url.query).get('token') != [order_id]:
        raise PayPalError('Destino PayPal invalido.')
    return href


def _verify_order(data, attempt, client):
    units = data.get('purchase_units')
    if data.get('id') != attempt.provider_reference or data.get('intent') != 'CAPTURE' or not isinstance(units, list) or len(units) != 1 or not isinstance(units[0], dict):
        raise PayPalError('Orden PayPal inconsistente.')
    unit = units[0]
    payee, amount = unit.get('payee'), unit.get('amount')
    ref = str(attempt.public_id)
    if (unit.get('reference_id') != ref or unit.get('custom_id') != ref
        or not isinstance(payee, dict) or payee.get('merchant_id') != client.merchant_id
        or not isinstance(amount, dict) or amount.get('currency_code') != 'USD'
        or amount.get('value') != usd_value(attempt.amount_minor)):
        raise PayPalError('Identidad o importe PayPal no coincide.')
    if data.get('status') not in ('CREATED', 'PAYER_ACTION_REQUIRED'):
        raise PayPalError('Estado PayPal requiere revision.')


@transaction.atomic
def _record(attempt_id, *, reference=None, pending=False):
    # Lock order then attempt, same direction as reservation.
    seed = PaymentAttempt.objects.get(pk=attempt_id)
    order = PaymentOrder.objects.select_for_update().get(pk=seed.order_id)
    attempt = PaymentAttempt.objects.select_for_update().get(pk=attempt_id)
    if attempt.status != 'STARTING' or order.status != 'OPEN':
        raise PayPalError('Intento requiere revision.')
    if reference is not None:
        if attempt.provider_reference not in (None, reference):
            raise PayPalError('Referencia PayPal inconsistente.')
        attempt.provider_reference = reference
    if pending:
        if not attempt.provider_reference:
            raise PayPalError('Referencia PayPal ausente.')
        attempt.status = 'PENDING'
    elif reference is None:
        attempt.status = 'REVIEW_REQUIRED'
        order.status = 'REVIEW_REQUIRED'
        order.save(update_fields=['status', 'updated_at'])
    attempt.save(update_fields=['provider_reference', 'status', 'updated_at'])
    return attempt


def start_paypal(*, buyer_id, public_id, quote_token):
    if transaction.get_connection().in_atomic_block:
        raise PayPalError('Inicio externo requiere confirmar la reserva primero.')
    with _client() as client:
        return_url = _return_url(getattr(settings, 'PAYPAL_SANDBOX_RETURN_URL', None))
        cancel_url = _return_url(getattr(settings, 'PAYPAL_SANDBOX_CANCEL_URL', None))
        attempt = _reserve(buyer_id=buyer_id, public_id=public_id, quote_token=quote_token, client=client)
        stage = "CREATE_ORDER"
        try:
            response = client.create_order(reference=str(attempt.public_id), amount_minor=attempt.amount_minor,
                return_url=return_url, cancel_url=cancel_url, request_id=str(attempt.public_id))
            stage = "VALIDATE_ORDER_ID"
            reference = _identifier(response.get('id'))

            stage = "RECORD_REFERENCE"
            attempt = _record(attempt.pk, reference=reference)

            stage = "VALIDATE_APPROVAL"
            approval = _approval(response, reference)

            stage = "GET_ORDER"
            verified = client.get_order(reference)

            stage = "VERIFY_ORDER"
            _verify_order(verified, attempt, client)

            stage = "RECORD_PENDING"
            attempt = _record(attempt.pk, pending=True, reference=reference)

        except (PayPalError, IntegrityError) as exc:
            diagnostics = {
                "stage": stage,
                "category": (
                    "INTEGRITY_ERROR"
                    if isinstance(exc, IntegrityError)
                    else "VALIDATION_ERROR"
                ),
            }

            if isinstance(exc, PayPalError):
                diagnostics.update(exc.diagnostics)

            _record(attempt.pk)

            raise PayPalError(
                'Inicio PayPal incierto. Requiere conciliacion antes de reintentar.',
                diagnostics=diagnostics,
            ) from None
        return dict(attempt_id=str(attempt.public_id), approval_url=approval, amount_minor=attempt.amount_minor,
                    currency='USD', environment='TEST')
