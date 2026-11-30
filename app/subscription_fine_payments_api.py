"""Private TEST/LIVE fine payment API; the provider return never commits money."""
import json
from urllib.parse import urlencode, urlsplit

from django.conf import settings
from transbank.common.integration_type import IntegrationType
from django.core import signing
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import JsonResponse, HttpResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect, csrf_exempt
from django.views.decorators.http import require_http_methods
from django.views.decorators.vary import vary_on_headers

from .auth_backends import BeatsCloudModelBackend
from .models import SubscriptionBreachResolution, SubscriptionFinePayment, Usuario
from .subscription_fine_checkout import (start_test_fine_payment, RETURN_PATH,
    _validate_return_url, _origin_matches, _enabled, _live_return_url, start_live_fine_payment)
from .subscription_fine_confirmation import confirm_test_fine_payment, confirm_live_fine_payment
from .subscription_fine_recovery import reconcile_test_fine_payment, reconcile_live_fine_payment

SALT = 'beatscloud.fine.return.v1'
MAX_ID = 9223372036854775807


def _error(message, status):
    return JsonResponse({'detail': message}, status=status)


def _owner(request):
    if not request.user.is_authenticated:
        return None, _error('Autenticacion requerida.', 401)
    user = request.user
    if request.headers.get('X-Report-Owner') != str(user.pk):
        return None, _error('Identidad de sesion no verificable.', 409)
    if not BeatsCloudModelBackend().user_can_authenticate(user) or not Usuario.objects.filter(
        user_id=user.pk, tipo_usu=Usuario.PRODUCTOR, cuenta_cerrada_en__isnull=True,
    ).exists():
        return None, _error('Operacion no disponible.', 403)
    return user.pk, None


def _body(request, keys, legacy_keys=None):
    if request.content_type != 'application/json':
        return None, _error('Se requiere JSON.', 415)
    if len(request.body) > 4096:
        return None, _error('Contenido demasiado extenso.', 413)
    try:
        data = json.loads(request.body.decode('utf-8'))
    except (ValueError, UnicodeError, RecursionError):
        return None, _error('JSON invalido.', 400)
    if not isinstance(data, dict) or (set(data) != set(keys) and (legacy_keys is None or set(data) != set(legacy_keys))):
        return None, _error('Parametros invalidos.', 400)
    return data, None


def _id(value):
    return type(value) is int and 1 <= value <= MAX_ID


def _frontend_origin():
    if settings.TRANSBANK_INTEGRATION_TYPE == IntegrationType.LIVE:
        return _live_return_url()[:-len(RETURN_PATH)]
    value = settings.FRONTEND_URL
    if not isinstance(value, str) or not value or value != value.strip():
        raise ValidationError('Origen de retorno no disponible.')
    parsed = urlsplit(value)
    if parsed.path not in ('', '/') or parsed.query or parsed.fragment:
        raise ValidationError('Origen de retorno no disponible.')
    origin = value.rstrip('/')
    _validate_return_url(origin + RETURN_PATH)
    return origin


def _result(owner, attempt_id, status, environment, **extra):
    return JsonResponse({'owner_id': str(owner), 'attempt_id': attempt_id,
                         'status': status, 'environment': environment, **extra})


@transaction.non_atomic_requests
@never_cache
@vary_on_headers('Cookie', 'X-Report-Owner')
@require_http_methods(['GET', 'POST'])
@csrf_protect
def subscription_fine_payments_api(request):
    owner, error = _owner(request)
    if error is not None:
        return error
    if request.method == 'GET':
        raw = request.GET.get('resolution_id', '')
        if (set(request.GET) != {'resolution_id'} or len(request.GET.getlist('resolution_id')) != 1
            or not raw.isascii() or not raw.isdigit() or len(raw) > 19 or not _id(int(raw))):
            return _error('Resolucion invalida.', 400)
        row = SubscriptionBreachResolution.objects.filter(pk=int(raw), report__producer__user_id=owner).first()
        if row is None:
            return _error('Operacion no disponible.', 404)
        attempt = SubscriptionFinePayment.objects.filter(resolution=row, payer_id=owner).order_by('-pk').first()
        enabled = False
        try:
            _enabled(row.payment.payment_environment)
            _frontend_origin()
            enabled = _origin_matches(row.payment)
        except (ValidationError, ValueError):
            pass
        return JsonResponse({'owner_id': str(owner), 'resolution_id': row.pk,
            'amount_clp': row.fine_amount_clp, 'fine_status': row.fine_status,
            'enabled': enabled, 'environment': row.payment.payment_environment,
            'attempt_id': attempt.pk if attempt else None, 'status': attempt.status if attempt else None})
    data, error = _body(request, ('resolution_id', 'accept', 'environment', 'amount_clp'),
                        legacy_keys=('resolution_id', 'accept'))
    if error is not None:
        return error
    if not _id(data['resolution_id']) or data['accept'] is not True:
        return _error('Se requiere aceptacion expresa.', 400)
    row = SubscriptionBreachResolution.objects.filter(pk=data['resolution_id'], report__producer__user_id=owner).first()
    if row is None:
        return _error('Operacion no disponible.', 409)
    environment = row.payment.payment_environment
    # Legacy callers may start TEST only. LIVE requires explicit environment and amount.
    if 'environment' not in data:
        if environment != 'TEST':
            return _error('Se requiere aceptacion expresa del importe LIVE.', 409)
    elif (data['environment'] != environment or not _id(data['amount_clp'])
          or data['amount_clp'] != row.fine_amount_clp):
        return _error('Importe o entorno cambiado.', 409)
    try:
        if environment == 'LIVE':
            result = start_live_fine_payment(resolution_id=row.pk, payer_id=owner)
        elif environment == 'TEST':
            result = start_test_fine_payment(resolution_id=row.pk, payer_id=owner,
                                             return_url=_frontend_origin() + RETURN_PATH)
        else:
            raise ValidationError('Origen no verificable.')
    except (ValidationError, ValueError):
        return _error('Operacion no disponible o no habilitada.', 409)
    extra = {'url': result.url, 'token': result.token} if result.url and result.token else {}
    return _result(owner, result.attempt_id, result.status, environment, **extra)


@never_cache
@csrf_exempt
@require_http_methods(['GET', 'POST'])
def subscription_fine_return_api(request):
    # Cross-site provider return. Read only: no session trust, no payment call.
    try:
        origin = _frontend_origin()
    except (ValidationError, ValueError):
        return _error('Retorno no disponible.', 503)
    data = request.POST if request.method == 'POST' else request.GET
    values = data.getlist('token_ws')
    query = {'fine_return': 'review'}
    if set(data) == {'token_ws'} and len(values) == 1:
        token = values[0]
        if 1 <= len(token) <= 255 and token.isascii() and all(c.isalnum() or c in '-_' for c in token):
            attempt = SubscriptionFinePayment.objects.filter(webpay_token=token).only('pk', 'payer_id').first()
            if attempt is not None:
                query = {'fine_return': 'confirm', 'fine_ticket': signing.dumps(
                    {'attempt_id': attempt.pk, 'payer_id': attempt.payer_id}, salt=SALT)}
    response = HttpResponse(status=303)
    response['Location'] = origin + '/?' + urlencode(query)
    response['Referrer-Policy'] = 'no-referrer'
    return response


@transaction.non_atomic_requests
@never_cache
@vary_on_headers('Cookie', 'X-Report-Owner')
@require_http_methods(['POST'])
@csrf_protect
def subscription_fine_confirm_api(request):
    owner, error = _owner(request)
    if error is not None:
        return error
    data, error = _body(request, ('ticket',))
    if error is not None:
        return error
    ticket = data['ticket']
    if not isinstance(ticket, str) or not 1 <= len(ticket) <= 2048:
        return _error('Retorno invalido.', 400)
    try:
        proof = signing.loads(ticket, salt=SALT, max_age=900)
        if (not isinstance(proof, dict) or set(proof) != {'attempt_id', 'payer_id'}
            or proof['payer_id'] != owner or not _id(proof['attempt_id'])):
            raise ValidationError('Retorno invalido.')
        attempt = SubscriptionFinePayment.objects.filter(pk=proof['attempt_id'], payer_id=owner).first()
        if attempt is None:
            raise ValidationError('Retorno invalido.')
        environment = attempt.payment_environment
        if environment not in ('TEST', 'LIVE'):
            raise ValidationError('Origen no verificable.')
        confirm = confirm_live_fine_payment if environment == 'LIVE' else confirm_test_fine_payment
        status = confirm(attempt_id=attempt.pk, payer_id=owner, token=attempt.webpay_token)
    except (signing.BadSignature, ValidationError, ValueError):
        return _error('Operacion no disponible o no habilitada.', 409)
    return _result(owner, attempt.pk, status, environment)


@transaction.non_atomic_requests
@never_cache
@vary_on_headers('Cookie', 'X-Report-Owner')
@require_http_methods(['POST'])
@csrf_protect
def subscription_fine_recover_api(request):
    owner, error = _owner(request)
    if error is not None:
        return error
    data, error = _body(request, ('attempt_id',))
    if error is not None:
        return error
    if not _id(data['attempt_id']):
        return _error('Intento invalido.', 400)
    try:
        attempt = SubscriptionFinePayment.objects.filter(pk=data['attempt_id'], payer_id=owner).first()
        if attempt is None or attempt.payment_environment not in ('TEST', 'LIVE'):
            raise ValidationError('Intento no verificable.')
        environment = attempt.payment_environment
        recover = reconcile_live_fine_payment if environment == 'LIVE' else reconcile_test_fine_payment
        status = recover(attempt_id=attempt.pk, payer_id=owner)
    except (ValidationError, ValueError):
        return _error('Operacion no disponible o no habilitada.', 409)
    return _result(owner, data['attempt_id'], status, environment)
