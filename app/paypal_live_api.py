"""Private LIVE checkout endpoints; no client-supplied provider evidence."""
import json
from django.conf import settings
from django.http import JsonResponse
from django.middleware.csrf import get_token
from .models import PaymentOrder, PaymentAttempt, Usuario
from .payment_orders import reserve_cart_order, reserve_subscription_order, cancel_unstarted_order
from .paypal_payments_api import _endpoint, _error, _fields, _positive_int, _token, InvalidInput
from .paypal_live_checkout import quote_live_checkout, start_live_checkout
from .paypal_live_delivery import confirm_and_deliver_live_checkout, recover_and_deliver_live_checkout


def _ready(kind):
    return (kind in ('CART', 'SUBSCRIPTION') and all(getattr(settings, name, False) is True for name in (
        'PAYPAL_LIVE_ENABLED', 'PAYPAL_LIVE_CONFIG_READY', 'PAYPAL_LIVE_CHECKOUT_ADAPTER_ENABLED',
        'PAYPAL_COMMERCIAL_FULFILLMENT_ENABLED')) and getattr(settings, 'PAYPAL_SANDBOX_ENABLED', None) is False
        and (kind == 'CART' or getattr(settings, 'PAYPAL_SUBSCRIPTION_ACTIVATION_ENABLED', False) is True))


def _artist(request):
    expected_owner = request.headers.get('X-BeatsCloud-Owner')
    if expected_owner is not None and expected_owner != str(request.user.pk):
        return False
    return Usuario.objects.filter(user_id=request.user.pk, user__is_active=True,
        tipo_usu=Usuario.ARTISTA, cuenta_cerrada_en__isnull=True).exists()


def _strict_body(request):
    if request.GET or request.content_type != 'application/json' or len(request.body) > 16384:
        raise InvalidInput()
    def unique(pairs):
        data = {}
        for key, value in pairs:
            if key in data:
                raise InvalidInput()
            data[key] = value
        return data
    try:
        data = json.loads(request.body.decode('utf-8'), object_pairs_hook=unique)
    except (ValueError, UnicodeError):
        raise InvalidInput() from None
    if not isinstance(data, dict):
        raise InvalidInput()
    return data


def _empty(request):
    _fields(_strict_body(request), ())


def _order(request, order_id):
    return PaymentOrder.objects.filter(public_id=order_id, buyer_id=request.user.pk).first()


def _attempt(request, attempt_id):
    return PaymentAttempt.objects.select_related('order').filter(public_id=attempt_id,
        order__buyer_id=request.user.pk, provider='PAYPAL', environment='LIVE').first()


def _data(order, attempt=None):
    result = dict(order_id=str(order.public_id), kind=order.kind, status=order.status,
        amount_clp=order.amount_clp, currency='CLP', environment='LIVE', provider='PAYPAL',
        fulfilled=bool(attempt and order.status == 'FULFILLED' and order.commercial_fulfilled_attempt_id == attempt.pk),
        attempt=None)
    if attempt is not None:
        result['attempt'] = dict(attempt_id=str(attempt.public_id), status=attempt.status,
            amount_minor=attempt.amount_minor, currency=attempt.currency,
            exchange_rate_clp_per_usd=str(attempt.exchange_rate_clp_per_usd))
    return result


@_endpoint('GET', sandbox=False)
def availability_api(request):
    if request.GET:
        raise InvalidInput()
    if not _artist(request):
        return _error('ACCOUNT_UNAVAILABLE', 403)
    get_token(request)
    return JsonResponse(dict(provider='PAYPAL', environment='LIVE', available=_ready('CART'),
        cart_available=_ready('CART'), subscription_available=_ready('SUBSCRIPTION'),
        fulfillment_available=_ready('CART')))


@_endpoint('POST', sandbox=False)
def reserve_api(request):
    if not _artist(request):
        return _error('ACCOUNT_UNAVAILABLE', 403)
    data = _strict_body(request)
    kind = data.get('kind')
    if kind not in ('CART', 'SUBSCRIPTION'):
        raise InvalidInput()
    if not _ready(kind):
        return _error('PAYPAL_LIVE_DISABLED', 503)
    if kind == 'CART':
        _fields(data, ('kind','expected_amount_clp'))
        order = reserve_cart_order(buyer_id=request.user.pk,
            expected_amount_clp=_positive_int(data['expected_amount_clp'], 99999999))
    else:
        _fields(data, ('kind','subscription_id','quote_token'), ('policy_acceptance_digest',))
        digest = data.get('policy_acceptance_digest')
        if digest is not None:
            _token(digest)
        order = reserve_subscription_order(buyer_id=request.user.pk,
            subscription_id=_positive_int(data['subscription_id'], 9223372036854775807),
            quote_token=_token(data['quote_token']), policy_acceptance_digest=digest)
    return JsonResponse(_data(order), status=201)


@_endpoint('GET', sandbox=False)
def status_api(request, order_id):
    if request.GET:
        raise InvalidInput()
    if not _artist(request):
        return _error('ACCOUNT_UNAVAILABLE', 403)
    order = _order(request, order_id)
    if order is None:
        return _error('ORDER_NOT_FOUND', 404)
    attempts = list(order.attempts.all()[:2])
    if len(attempts) > 1 or any(a.provider != 'PAYPAL' or a.environment != 'LIVE' for a in attempts):
        return _error('ORDER_NOT_FOUND', 404)
    if order.status == 'TEST_COMPLETED':
        return _error('ORDER_NOT_FOUND', 404)
    return JsonResponse(_data(order, attempts[0] if attempts else None))


@_endpoint('POST', sandbox=False)
def cancel_api(request, order_id):
    _empty(request)
    if not _artist(request):
        return _error('ACCOUNT_UNAVAILABLE', 403)
    order = _order(request, order_id)
    if order is None:
        return _error('ORDER_NOT_FOUND', 404)
    # Safe local cancellation even when LIVE disabled; service refuses any attempt.
    return JsonResponse(_data(cancel_unstarted_order(buyer_id=request.user.pk, public_id=order_id)))


@_endpoint('POST', sandbox=False)
def quote_api(request, order_id):
    _empty(request)
    if not _artist(request):
        return _error('ACCOUNT_UNAVAILABLE', 403)
    order = _order(request, order_id)
    if order is None:
        return _error('ORDER_NOT_FOUND', 404)
    if not _ready(order.kind):
        return _error('PAYPAL_LIVE_DISABLED', 503)
    q = quote_live_checkout(buyer_id=request.user.pk, public_id=order_id)
    return JsonResponse({key: q[key] for key in ('kind','amount_clp','amount_minor','currency',
        'rate','environment','quote_token','expires_in')})


@_endpoint('POST', sandbox=False)
def start_api(request, order_id):
    data = _strict_body(request)
    _fields(data, ('quote_token',))
    token = _token(data['quote_token'])
    if not _artist(request):
        return _error('ACCOUNT_UNAVAILABLE', 403)
    order = _order(request, order_id)
    if order is None:
        return _error('ORDER_NOT_FOUND', 404)
    if not _ready(order.kind):
        return _error('PAYPAL_LIVE_DISABLED', 503)
    result = start_live_checkout(buyer_id=request.user.pk, public_id=order_id, quote_token=token)
    return JsonResponse(result, status=201)


def _complete(request, attempt_id, action):
    _empty(request)
    if not _artist(request):
        return _error('ACCOUNT_UNAVAILABLE', 403)
    attempt = _attempt(request, attempt_id)
    if attempt is None:
        return _error('ATTEMPT_NOT_FOUND', 404)
    if not _ready(attempt.order.kind):
        return _error('PAYPAL_LIVE_DISABLED', 503)
    action(buyer_id=request.user.pk, attempt_id=attempt_id)
    attempt = _attempt(request, attempt_id)
    return JsonResponse(_data(attempt.order, attempt))


@_endpoint('POST', sandbox=False)
def confirm_api(request, attempt_id):
    return _complete(request, attempt_id, confirm_and_deliver_live_checkout)


@_endpoint('POST', sandbox=False)
def recover_api(request, attempt_id):
    return _complete(request, attempt_id, recover_and_deliver_live_checkout)
