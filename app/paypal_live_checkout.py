"""Internal LIVE checkout orchestration. No public routes or entitlement delivery."""
from decimal import Decimal, ROUND_HALF_UP
from uuid import UUID
from django.conf import settings
from django.core import signing
from django.db import connection, transaction, IntegrityError
from django.utils import timezone
from beatcloud.paypal_live_settings import _rate
from .models import PaymentOrder, PaymentAttempt
from .payment_orders import _lock_artist, PaymentOrderError
from .payment_checkout_conflicts import require_no_unresolved_webpay, CheckoutConflict
from .paypal_client import PayPalError, usd_value
from .paypal_live_checkout_client import PayPalLiveCheckoutClient, enabled, identifier, merchant_fingerprint, require

SALT = 'beatscloud.paypal.live.checkout.v1'
QUOTE_AGE = 300


def _outside():
    require(not connection.in_atomic_block and connection.get_autocommit())


def _flags(kind):
    require(kind in ('CART', 'SUBSCRIPTION'))
    require(all(getattr(settings, k, False) is True for k in (
        'PAYPAL_LIVE_ENABLED', 'PAYPAL_LIVE_CONFIG_READY', 'PAYPAL_LIVE_CHECKOUT_ADAPTER_ENABLED',
        'PAYPAL_COMMERCIAL_FULFILLMENT_ENABLED')))
    require(getattr(settings, 'PAYPAL_SANDBOX_ENABLED', None) is False)
    if kind == 'SUBSCRIPTION':
        require(getattr(settings, 'PAYPAL_SUBSCRIPTION_ACTIVATION_ENABLED', False) is True)


def _buyer(buyer_id):
    try:
        _lock_artist(buyer_id)
        require_no_unresolved_webpay(buyer_id)
    except (PaymentOrderError, CheckoutConflict):
        raise PayPalError('Cuenta u orden no disponible.') from None


def _owned_order(buyer_id, public_id):
    require(isinstance(public_id, UUID) and public_id.int != 0)
    _buyer(buyer_id)
    order = PaymentOrder.objects.select_for_update().filter(buyer_id=buyer_id, public_id=public_id).first()
    require(order is not None)
    _flags(order.kind)
    return order


def _terms(order):
    raw = getattr(settings, 'PAYPAL_LIVE_CLP_PER_USD', None)
    require(_rate(raw))
    rate = Decimal(raw)
    minor = int((Decimal(order.amount_clp)*100/rate).quantize(Decimal(1), rounding=ROUND_HALF_UP))
    usd_value(minor)
    return dict(order=str(order.public_id), buyer=order.buyer_id, kind=order.kind,
                amount_clp=order.amount_clp, amount_minor=minor, currency='USD', rate=str(rate),
                environment='LIVE', merchant=merchant_fingerprint(getattr(settings, 'PAYPAL_LIVE_MERCHANT_ID', None)))


@transaction.atomic
def quote_live_checkout(*, buyer_id, public_id):
    order = _owned_order(buyer_id, public_id)
    require(order.status == 'OPEN' and not order.attempts.exists())
    terms = _terms(order)
    return {**terms, 'quote_token': signing.dumps(terms, salt=SALT), 'expires_in': QUOTE_AGE}


@transaction.atomic
def _reserve(buyer_id, public_id, token):
    order = _owned_order(buyer_id, public_id)
    require(order.status == 'OPEN' and not order.attempts.exists())
    require(isinstance(token, str) and 1 <= len(token) <= 4096)
    terms = _terms(order)
    try:
        signed = signing.loads(token, salt=SALT, max_age=QUOTE_AGE)
    except (signing.BadSignature, ValueError, TypeError):
        raise PayPalError('Cotizacion comercial invalida o vencida.') from None
    require(signed == terms)
    return PaymentAttempt.objects.create(order=order, provider='PAYPAL', environment='LIVE',
        currency='USD', merchant_fingerprint=terms['merchant'], amount_minor=terms['amount_minor'],
        exchange_rate_clp_per_usd=Decimal(terms['rate']), status='STARTING')


def _locked(buyer_id, attempt_id):
    require(isinstance(attempt_id, UUID) and attempt_id.int != 0)
    _buyer(buyer_id)
    seed = PaymentAttempt.objects.filter(public_id=attempt_id, order__buyer_id=buyer_id).first()
    require(seed is not None)
    order = PaymentOrder.objects.select_for_update().get(pk=seed.order_id)
    attempt = PaymentAttempt.objects.select_for_update().get(pk=seed.pk, order=order)
    _flags(order.kind)
    require(attempt.provider == 'PAYPAL' and attempt.environment == 'LIVE' and attempt.currency == 'USD'
        and attempt.merchant_fingerprint == merchant_fingerprint(getattr(settings, 'PAYPAL_LIVE_MERCHANT_ID', None)))
    return order, attempt


@transaction.atomic
def _creation_record(buyer_id, attempt_id, *, reference=None, pending=False, uncertain=False):
    order, attempt = _locked(buyer_id, attempt_id)
    require(order.status == 'OPEN' and attempt.status == 'STARTING')
    if reference is not None:
        reference = identifier(reference)
        require(attempt.provider_reference in (None, reference))
        attempt.provider_reference = reference
    if pending:
        identifier(attempt.provider_reference)
        attempt.status = 'PENDING'
    elif uncertain:
        attempt.status = 'REVIEW_REQUIRED'
        order.status = 'REVIEW_REQUIRED'
        order.save(update_fields=['status', 'updated_at'])
    attempt.save(update_fields=['provider_reference', 'status', 'updated_at'])
    return attempt


def start_live_checkout(*, buyer_id, public_id, quote_token):
    _outside()
    attempt = _reserve(buyer_id, public_id, quote_token)
    try:
        with PayPalLiveCheckoutClient(attempt=attempt) as transport:
            response = transport.create_order()
        attempt = _creation_record(buyer_id, attempt.public_id, reference=identifier(response.get('id')))
        with PayPalLiveCheckoutClient(attempt=attempt) as transport:
            approval = transport.approval_url(response)
            verified = transport.get_order()
            require(verified.get('status') in ('CREATED', 'PAYER_ACTION_REQUIRED'))
            require(not transport._unit(verified).get('payments'))
        attempt = _creation_record(buyer_id, attempt.public_id, pending=True)
    except (PayPalError, IntegrityError):
        # STARTING is also a durable block if this transition fails or the process dies.
        try:
            _creation_record(buyer_id, attempt.public_id, uncertain=True)
        except (PayPalError, IntegrityError):
            pass
        raise PayPalError('Inicio comercial incierto; no repetir la orden.') from None
    return dict(attempt_id=str(attempt.public_id), approval_url=approval, amount_minor=attempt.amount_minor,
                currency='USD', environment='LIVE', status='PENDING', fulfilled=False)


@transaction.atomic
def _read(buyer_id, attempt_id):
    order, attempt = _locked(buyer_id, attempt_id)
    identifier(attempt.provider_reference)
    require((order.status, attempt.status) in (('OPEN','PENDING'), ('REVIEW_REQUIRED','REVIEW_REQUIRED'),
        ('REVIEW_REQUIRED','CAPTURED'), ('FULFILLED','CAPTURED')))
    return attempt


@transaction.atomic
def _claim(buyer_id, attempt_id):
    order, attempt = _locked(buyer_id, attempt_id)
    require(order.status == 'OPEN' and attempt.status == 'PENDING')
    identifier(attempt.provider_reference)
    attempt.status = 'REVIEW_REQUIRED'
    attempt.save(update_fields=['status', 'updated_at'])
    order.status = 'REVIEW_REQUIRED'
    order.save(update_fields=['status', 'updated_at'])
    return attempt


@transaction.atomic
def _finish(buyer_id, attempt_id, capture_id):
    capture_id = identifier(capture_id)
    order, attempt = _locked(buyer_id, attempt_id)
    if attempt.status == 'CAPTURED':
        require(order.status in ('REVIEW_REQUIRED','FULFILLED') and attempt.capture_reference == capture_id)
        return attempt
    require(order.status == 'REVIEW_REQUIRED' and attempt.status == 'REVIEW_REQUIRED')
    attempt.capture_reference = capture_id
    attempt.capture_verified_at = timezone.now()
    attempt.status = 'CAPTURED'
    attempt.save(update_fields=['capture_reference','capture_verified_at','status','updated_at'])
    return attempt


def _result(attempt):
    return dict(attempt_id=str(attempt.public_id), status='CAPTURED', environment='LIVE',
                currency='USD', amount_minor=attempt.amount_minor, fulfilled=attempt.order.status == 'FULFILLED')


def confirm_live_checkout(*, buyer_id, attempt_id):
    _outside()
    attempt = _read(buyer_id, attempt_id)
    if attempt.status == 'CAPTURED':
        return _result(attempt)
    require(attempt.status == 'PENDING')
    # A read-only check before claiming lets a customer return after approval.
    with PayPalLiveCheckoutClient(attempt=attempt) as transport:
        raw = transport.get_order()
        require(raw.get('status') == 'APPROVED' and not transport._unit(raw).get('payments'))
    attempt = _claim(buyer_id, attempt_id)
    try:
        with PayPalLiveCheckoutClient(attempt=attempt) as transport:
            capture_id = transport.capture_order()
        return _result(_finish(buyer_id, attempt_id, capture_id))
    except (PayPalError, IntegrityError):
        raise PayPalError('Captura comercial incierta; solo conciliacion de lectura.') from None


def recover_live_checkout(*, buyer_id, attempt_id):
    _outside()
    attempt = _read(buyer_id, attempt_id)
    if attempt.status == 'CAPTURED':
        return _result(attempt)
    require(attempt.status == 'REVIEW_REQUIRED')
    try:
        with PayPalLiveCheckoutClient(attempt=attempt) as transport:
            capture_id = transport.confirmed_capture(transport.get_order())
        return _result(_finish(buyer_id, attempt_id, capture_id))
    except (PayPalError, IntegrityError):
        raise PayPalError('Captura no confirmada; requiere revision.') from None
