"""Local DEMO only: evidence and synthetic download, never commercial fulfillment."""
from pathlib import Path
from decimal import Decimal, ROUND_HALF_UP
from django.conf import settings
from django.http import JsonResponse, FileResponse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET
from beatcloud.paypal_live_settings import LIVE_FLAGS
from .models import PaymentOrder, Usuario, Track


def _enabled():
    db = settings.DATABASES.get('default', {})
    return (settings.DEBUG is True and settings.PAYPAL_SANDBOX_ENABLED is True
            and not settings.PAYPAL_LIVE_ENABLED
            and all(not getattr(settings, flag, False) for flag in LIVE_FLAGS)
            and settings.FRONTEND_URL == 'https://localhost'
            and set(settings.DATABASES) == {'default'}
            and db.get('ENGINE') == 'django.db.backends.postgresql'
            and db.get('HOST') == '127.0.0.1' and str(db.get('PORT')) == '5432'
            and db.get('NAME') == 'beatscloud_demo_bc6ba7d04f4e'
            and db.get('USER') == 'bc_demo_bc6ba7d04f4e')


def _error(code, status):
    return JsonResponse({'error': code}, status=status)


def _authorize(request):
    if not _enabled():
        return _error('DEMO_DISABLED', 503)
    user = request.user
    if not user.is_authenticated:
        return _error('AUTHENTICATION_REQUIRED', 401)
    owner = request.headers.get('X-BeatsCloud-Owner')
    if (not user.is_active or (owner is not None and owner != str(user.pk))
            or not Usuario.objects.filter(user_id=user.pk, tipo_usu=Usuario.ARTISTA,
                                          cuenta_cerrada_en__isnull=True).exists()):
        return _error('ACCOUNT_UNAVAILABLE', 403)
    return None


def _orders(buyer_id):
    return PaymentOrder.objects.filter(buyer_id=buyer_id, kind='CART', status='TEST_COMPLETED').select_related('sandbox_completed_attempt')


def _receipt(order):
    a = order.sandbox_completed_attempt
    if (a is None or a.order_id != order.pk or a.environment != 'TEST' or a.provider != 'PAYPAL'
            or a.status != 'CAPTURED' or a.currency != 'USD' or a.amount_minor <= 0
            or not a.provider_reference or not a.capture_reference
            or not a.capture_verified_at or not order.sandbox_completed_at
            or not order.created_at <= a.capture_verified_at <= order.sandbox_completed_at <= timezone.now()):
        return None
    rate = a.exchange_rate_clp_per_usd
    if rate is None or not rate.is_finite() or rate <= 0:
        return None
    if int((Decimal(order.amount_clp)*100/rate).quantize(Decimal('1'), rounding=ROUND_HALF_UP)) != a.amount_minor:
        return None
    snapshot = order.cart_snapshot
    # Scope intentionally limited to the one synthetic seeded product.
    if not isinstance(snapshot, list) or len(snapshot) != 1:
        return None
    item = snapshot[0]
    if (not isinstance(item, dict) or type(item.get('track_id')) is not int
            or item.get('precio') != 1000 or item.get('iva') != 190 or order.amount_clp != 1190):
        return None
    track = Track.objects.filter(pk=item['track_id'], nombre_track='Beat DEMO Sandbox',
        track='canciones/ddpb90-demo.wav', usuario__user__username='demo_productor').first()
    if track is None:
        return None
    return {'order_id': str(order.public_id), 'status': 'TEST_COMPLETED', 'environment': 'TEST',
            'provider': 'PAYPAL', 'commercial_entitlements_granted': False,
            'amount_clp': order.amount_clp, 'amount_minor': a.amount_minor, 'currency': 'USD',
            'completed_at': order.sandbox_completed_at.isoformat(),
            'track_id': track.pk, 'title': track.nombre_track}


def _subscription_receipt(order, now=None):
    # A read-only demonstration entitlement, not a commercial membership.
    from calendar import monthrange
    now = timezone.now() if now is None else now
    a = order.sandbox_completed_attempt
    if (order.kind != 'SUBSCRIPTION' or order.status != 'TEST_COMPLETED'
            or a is None or a.order_id != order.pk or a.environment != 'TEST'
            or a.provider != 'PAYPAL' or a.status != 'CAPTURED' or a.currency != 'USD'
            or not a.provider_reference or not a.capture_reference
            or not a.capture_verified_at or not order.sandbox_completed_at
            or not order.created_at <= a.capture_verified_at <= order.sandbox_completed_at <= now):
        return None
    snapshot = order.subscription_snapshot
    if (not isinstance(snapshot, dict) or snapshot.get('detalle') != 'Plan DEMO Sandbox'
            or snapshot.get('precio') != 5000 or snapshot.get('duracion_cantidad') != 1
            or snapshot.get('duracion_unidad') != 'meses' or snapshot.get('beneficios') != ['Contenido de prueba']
            or order.amount_clp != 5000 or a.amount_minor != 500 or a.exchange_rate_clp_per_usd != Decimal('1000')
            or order.subscription_id is None):
        return None
    from .models import Suscripcion
    if not Suscripcion.objects.filter(pk=order.subscription_id, user__user__username='demo_productor').exists():
        return None
    begins = order.sandbox_completed_at
    year, month = (begins.year + (begins.month == 12), begins.month % 12 + 1)
    ends = begins.replace(year=year, month=month, day=min(begins.day, monthrange(year,month)[1]))
    active = begins <= now < ends
    return {'order_id': str(order.public_id), 'environment': 'TEST', 'provider': 'PAYPAL',
            'status': 'TEST_COMPLETED', 'commercial_entitlements_granted': False,
            'title': snapshot['detalle'], 'amount_clp': 5000, 'amount_minor': 500, 'currency': 'USD',
            'completed_at': begins.isoformat(), 'expires_at': ends.isoformat(),
            'duration_count': 1, 'duration_unit': 'meses', 'active': active,
            'demo_content': 'Contenido de prueba: acceso ficticio al plan mensual.' if active else None}


@never_cache
@require_GET
def receipts_api(request):
    denied = _authorize(request)
    if denied is not None:
        return denied
    rows = []
    for order in _orders(request.user.pk).order_by('-sandbox_completed_at', '-pk')[:50]:
        receipt = _receipt(order)
        if receipt is not None:
            rows.append(receipt)
    subscriptions = []
    for order in PaymentOrder.objects.filter(buyer_id=request.user.pk, kind='SUBSCRIPTION', status='TEST_COMPLETED').select_related('sandbox_completed_attempt').order_by('-sandbox_completed_at', '-pk')[:50]:
        receipt = _subscription_receipt(order)
        if receipt is not None:
            subscriptions.append(receipt)
    return JsonResponse({'environment': 'TEST', 'owner_id': str(request.user.pk), 'receipts': rows, 'subscriptions': subscriptions})


@never_cache
@require_GET
def download_api(request, order_id, track_id):
    denied = _authorize(request)
    if denied is not None:
        return denied
    order = _orders(request.user.pk).filter(public_id=order_id).first()
    receipt = _receipt(order) if order is not None else None
    if receipt is None or receipt['track_id'] != track_id:
        return _error('DEMO_FILE_NOT_FOUND', 404)
    media = Path(settings.MEDIA_ROOT)
    expected = Path(settings.BASE_DIR) / 'media'
    folder = media / 'canciones'
    path = folder / 'ddpb90-demo.wav'
    if (media.resolve() != expected.resolve() or media.is_symlink() or folder.is_symlink()
            or path.is_symlink() or not path.is_file() or path.resolve().parent != folder.resolve()):
        return _error('DEMO_FILE_NOT_FOUND', 404)
    response = FileResponse(path.open('rb'), as_attachment=True, filename='Beat-DEMO-Sandbox.wav', content_type='audio/wav')
    response['X-Content-Type-Options'] = 'nosniff'
    return response
