"""Private LIVE economic operations; no client-supplied provider evidence."""
from functools import wraps
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction, connection
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.cache import never_cache
from .auth_backends import BeatsCloudModelBackend
from .models import (Usuario, PayPalSubscriptionBreachObligation, PayPalSubscriptionFineReservation,
    PayPalSubscriptionFinePaymentIntent, PayPalSubscriptionFineOrder, PayPalSubscriptionFineCapture,
    PayPalSubscriptionRefundAttempt)
from .paypal_live_api import _strict_body, _fields, _positive_int, _token, InvalidInput, _error
from .paypal_subscription_fine_reservation import reserve_paypal_subscription_fine
from .paypal_subscription_fine_quote import quote_paypal_subscription_fine
from .paypal_subscription_fine_persistence import persist_paypal_subscription_fine_quote
from .paypal_subscription_fine_order import create_paypal_subscription_fine_order
from .paypal_subscription_fine_capture import capture_paypal_subscription_fine, reconcile_paypal_subscription_fine
from .paypal_subscription_fine_gateway import PayPalSubscriptionFineGateway, FineGatewayError, identifier
from .paypal_subscription_refund_gateway import PayPalSubscriptionRefundGateway, RefundGatewayError
from .paypal_subscription_refund_reservation import reserve_paypal_subscription_refund
from .paypal_subscription_refund_processing import process_paypal_subscription_refund, reconcile_paypal_subscription_refund

COMMON = ('PAYPAL_LIVE_ENABLED', 'PAYPAL_LIVE_CONFIG_READY')
FINE = ('PAYPAL_SUBSCRIPTION_FINE_RESERVATION_ENABLED', 'PAYPAL_SUBSCRIPTION_FINE_QUOTE_ENABLED',
        'PAYPAL_SUBSCRIPTION_FINE_ORDER_ENABLED', 'PAYPAL_SUBSCRIPTION_FINE_CAPTURE_ENABLED', 'PAYPAL_LIVE_FINE_ADAPTER_ENABLED')
REFUND = ('PAYPAL_SUBSCRIPTION_REFUND_RESERVATION_ENABLED', 'PAYPAL_SUBSCRIPTION_REFUND_PROCESSING_ENABLED',
          'PAYPAL_LIVE_REFUND_ADAPTER_ENABLED')


def _ready(flags):
    return (all(getattr(settings, f, False) is True for f in COMMON + flags)
            and getattr(settings, 'PAYPAL_SANDBOX_ENABLED', None) is False)


def _private(flags, admin=False):
    def decorator(fn):
        @transaction.non_atomic_requests
        @never_cache
        @csrf_protect
        @wraps(fn)
        def view(request, *args, **kwargs):
            if request.method != 'POST':
                return _error('METHOD_NOT_ALLOWED', 405)
            user = request.user
            if not user.is_authenticated:
                return _error('AUTH_REQUIRED', 401)
            if not user.is_active or not BeatsCloudModelBackend().user_can_authenticate(user):
                return _error('ACCOUNT_UNAVAILABLE', 403)
            owner = request.headers.get('X-Report-Owner')
            if owner is not None and owner != str(user.pk):
                return _error('ACCOUNT_CHANGED', 409)
            if admin:
                allowed = user.is_staff and user.is_superuser
            else:
                allowed = Usuario.objects.filter(user_id=user.pk, tipo_usu=Usuario.PRODUCTOR,
                    cuenta_cerrada_en__isnull=True).exists()
            if not allowed:
                return _error('ACCOUNT_UNAVAILABLE', 403)
            if not _ready(flags):
                return _error('PAYPAL_LIVE_DISABLED', 503)
            if connection.in_atomic_block or not connection.get_autocommit():
                return _error('TRANSACTION_UNAVAILABLE', 409)
            try:
                return fn(request, *args, **kwargs)
            except InvalidInput:
                return _error('INVALID_INPUT', 400)
            except (ValidationError, FineGatewayError, RefundGatewayError):
                return _error('OPERATION_REQUIRES_REVIEW', 409)
        return view
    return decorator


def _id(value):
    return _positive_int(value, 9223372036854775807)


def _credentials():
    return dict(client_id=settings.PAYPAL_LIVE_CLIENT_ID, client_secret=settings.PAYPAL_LIVE_CLIENT_SECRET,
                merchant_id=settings.PAYPAL_LIVE_MERCHANT_ID)


class _FineGateway(PayPalSubscriptionFineGateway):
    def approval_for_order(self, reference):
        # Resume only from fresh provider evidence. Never synthesize a checkout URL.
        ref = identifier(reference)
        raw = self._api('GET', '/v2/checkout/orders/' + ref)
        data = self._normalize(raw, ref)
        if data['status'] not in ('CREATED', 'PAYER_ACTION_REQUIRED') or data['captures']:
            return None
        return self._approval(raw, ref)


def _fine_gateway(intent):
    return _FineGateway(intent=intent, return_url=settings.PAYPAL_LIVE_RETURN_URL,
        cancel_url=settings.PAYPAL_LIVE_CANCEL_URL, **_credentials())


def _refund_gateway(reservation):
    return PayPalSubscriptionRefundGateway(reservation=reservation, **_credentials())


def _owned_intent(request, intent_id):
    return PayPalSubscriptionFinePaymentIntent.objects.filter(pk=_id(intent_id), reservation__payer_id=request.user.pk,
        reservation__obligation__report__producer__user_id=request.user.pk).first()


def _owned_order(request, order_id):
    return PayPalSubscriptionFineOrder.objects.filter(pk=_id(order_id), intent__reservation__payer_id=request.user.pk,
        intent__reservation__obligation__report__producer__user_id=request.user.pk).first()


def _intent_data(intent):
    return dict(intent_id=intent.pk, reservation_id=intent.reservation_id, amount_clp=intent.amount_clp,
        amount_minor=intent.amount_minor, currency=intent.currency, rate_clp_per_usd=str(intent.rate_clp_per_usd))


@never_cache
@csrf_protect
def fine_state_api(request, obligation_id):
    if request.method != 'GET':
        return _error('METHOD_NOT_ALLOWED', 405)
    user = request.user
    if not user.is_authenticated:
        return _error('AUTH_REQUIRED', 401)
    if not user.is_active or not BeatsCloudModelBackend().user_can_authenticate(user):
        return _error('ACCOUNT_UNAVAILABLE', 403)
    if request.headers.get('X-Report-Owner') != str(user.pk):
        return _error('ACCOUNT_CHANGED', 409)
    if request.GET or not 1 <= obligation_id <= 9223372036854775807:
        return _error('INVALID_INPUT', 400)
    profile = Usuario.objects.filter(user_id=user.pk, tipo_usu=Usuario.PRODUCTOR,
        cuenta_cerrada_en__isnull=True).first()
    if profile is None:
        return _error('ACCOUNT_UNAVAILABLE', 403)
    obligation = PayPalSubscriptionBreachObligation.objects.filter(pk=obligation_id,
        report__producer_id=profile.pk, report__status='RESOLVED').select_related(
        'fine_reservation__payment_intent__provider_order__capture_execution').first()
    if obligation is None:
        return _error('OBLIGATION_NOT_FOUND', 404)
    reservation = getattr(obligation, 'fine_reservation', None)
    if reservation is not None and reservation.payer_id != user.pk:
        return _error('OPERATION_REQUIRES_REVIEW', 409)
    intent = getattr(reservation, 'payment_intent', None)
    order = getattr(intent, 'provider_order', None)
    capture = getattr(order, 'capture_execution', None)
    return JsonResponse(dict(owner_id=str(user.pk), provider='PAYPAL', environment='LIVE',
        obligation_id=obligation.pk, amount_clp=obligation.fine_amount_clp, enabled=_ready(FINE),
        reservation_id=reservation.pk if reservation else None,
        intent=_intent_data(intent) if intent else None,
        order=dict(order_id=order.pk, status=order.status,
                   capture_status=capture.status if capture else None) if order else None))


@_private(FINE)
def fine_quote_api(request, obligation_id):
    data = _strict_body(request); _fields(data, ('expected_amount_clp',))
    amount = _positive_int(data['expected_amount_clp'], 99999999)
    if not PayPalSubscriptionBreachObligation.objects.filter(pk=_id(obligation_id), report__producer__user_id=request.user.pk).exists():
        return _error('OBLIGATION_NOT_FOUND', 404)
    reservation, _ = reserve_paypal_subscription_fine(obligation_id=obligation_id, payer_id=request.user.pk,
        expected_amount_clp=amount)
    intent = PayPalSubscriptionFinePaymentIntent.objects.filter(reservation=reservation).first()
    if intent is not None:
        return JsonResponse(dict(accepted=True, **_intent_data(intent)))
    quote = quote_paypal_subscription_fine(reservation_id=reservation.pk, payer_id=request.user.pk)
    return JsonResponse(dict(accepted=False, **{k:quote[k] for k in ('reservation_id','amount_clp','amount_minor',
        'currency','rate_clp_per_usd','quote_token','expires_in_seconds')}))


@_private(FINE)
def fine_accept_api(request, reservation_id):
    data = _strict_body(request); _fields(data, ('quote_token',))
    if not PayPalSubscriptionFineReservation.objects.filter(pk=_id(reservation_id), payer_id=request.user.pk).exists():
        return _error('RESERVATION_NOT_FOUND', 404)
    intent, created = persist_paypal_subscription_fine_quote(reservation_id=reservation_id,
        payer_id=request.user.pk, quote_token=_token(data['quote_token']))
    return JsonResponse(_intent_data(intent), status=201 if created else 200)


@_private(FINE)
def fine_start_api(request, intent_id):
    _fields(_strict_body(request), ())
    intent = _owned_intent(request, intent_id)
    if intent is None:
        return _error('INTENT_NOT_FOUND', 404)
    with _fine_gateway(intent) as gateway:
        order = create_paypal_subscription_fine_order(intent_id=intent.pk, payer_id=request.user.pk, gateway=gateway)
        capture = PayPalSubscriptionFineCapture.objects.filter(order=order).first()
        approval = None
        if order.status == 'PENDING' and capture is None:
            try:
                approval = gateway.approval_url or gateway.approval_for_order(order.provider_reference)
            except FineGatewayError:
                pass
        return JsonResponse(dict(order_id=order.pk, status=capture.status if capture else order.status,
            approval_url=approval))


def _fine_complete(request, order_id, action):
    _fields(_strict_body(request), ())
    order = _owned_order(request, order_id)
    if order is None:
        return _error('ORDER_NOT_FOUND', 404)
    with _fine_gateway(order.intent) as gateway:
        row = action(order_id=order.pk, payer_id=request.user.pk, gateway=gateway)
    return JsonResponse(dict(order_id=order.pk, status=row.status, confirmed=row.status == 'CONFIRMED'))


@_private(FINE)
def fine_confirm_api(request, order_id):
    return _fine_complete(request, order_id, capture_paypal_subscription_fine)


@_private(FINE)
def fine_recover_api(request, order_id):
    return _fine_complete(request, order_id, reconcile_paypal_subscription_fine)


@_private(REFUND, admin=True)
def refund_reserve_api(request, obligation_id):
    _fields(_strict_body(request), ())
    reservation, created = reserve_paypal_subscription_refund(obligation_id=_id(obligation_id), actor_id=request.user.pk)
    return JsonResponse(dict(reservation_id=reservation.pk, amount_minor=reservation.amount_minor,
        currency='USD'), status=201 if created else 200)


def _refund_complete(request, reservation_id, action, submit=False):
    data = _strict_body(request)
    _fields(data, ('confirm',) if submit else ())
    if submit and data['confirm'] is not True:
        raise InvalidInput()
    reservation = PayPalSubscriptionRefundAttempt.objects.filter(pk=_id(reservation_id)).first()
    if reservation is None:
        return _error('RESERVATION_NOT_FOUND', 404)
    # Revalidate administrator and contract before constructing a gateway.
    checked, created = reserve_paypal_subscription_refund(obligation_id=reservation.obligation_id, actor_id=request.user.pk)
    if created or checked.pk != reservation.pk:
        raise ValidationError('Reserva inconsistente.')
    with _refund_gateway(checked) as gateway:
        state = action(reservation_id=checked.pk, actor_id=request.user.pk, gateway=gateway)
    return JsonResponse(dict(reservation_id=checked.pk, status=state, confirmed=state == 'CONFIRMED'))


@_private(REFUND, admin=True)
def refund_process_api(request, reservation_id):
    return _refund_complete(request, reservation_id, process_paypal_subscription_refund, submit=True)


@_private(REFUND, admin=True)
def refund_recover_api(request, reservation_id):
    return _refund_complete(request, reservation_id, reconcile_paypal_subscription_refund)
