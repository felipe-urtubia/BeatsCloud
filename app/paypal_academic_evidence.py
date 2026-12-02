"""Read-only proof for academic TEST deliveries; not a LIVE authorization."""
from copy import deepcopy
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation
import re
from uuid import UUID


class EvidenceError(ValueError):
    pass


def require(ok):
    if not ok:
        raise EvidenceError('Evidencia Sandbox no verificable.')


def integer(value, low=1, high=9223372036854775807):
    return type(value) is int and low <= value <= high


def aware(value):
    return isinstance(value, datetime) and value.utcoffset() is not None


def reference(value):
    return isinstance(value, str) and re.fullmatch(r'[A-Za-z0-9_-]{1,64}', value) is not None


def verified_test_evidence(order, *, owner_id, now):
    """Validate persisted order and linked attempt. Caller must authorize and load from DB."""
    require(integer(owner_id) and order.buyer_id == owner_id and integer(order.pk))
    require(isinstance(order.public_id, UUID) and order.status == 'TEST_COMPLETED'
            and order.kind in ('CART', 'SUBSCRIPTION') and order.currency == 'CLP'
            and integer(order.amount_clp, 1, 99999999))
    require(order.commercial_fulfilled_attempt_id is None and order.commercial_fulfilled_at is None)
    a = order.sandbox_completed_attempt
    require(a is not None and integer(a.pk) and a.pk == order.sandbox_completed_attempt_id
            and a.order_id == order.pk and isinstance(a.public_id, UUID))
    require(a.provider == 'PAYPAL' and a.environment == 'TEST' and a.status == 'CAPTURED'
            and a.currency == 'USD' and integer(a.amount_minor, 1, 999999999999))
    require(reference(a.provider_reference) and reference(a.capture_reference)
            and isinstance(a.merchant_fingerprint, str)
            and re.fullmatch(r'[0-9a-f]{64}', a.merchant_fingerprint) is not None)
    times = (order.created_at, a.capture_verified_at, order.sandbox_completed_at, now)
    require(all(aware(t) for t in times) and times[0] <= times[1] <= times[2] <= times[3])
    rate = a.exchange_rate_clp_per_usd
    require(isinstance(rate, Decimal) and rate.is_finite() and Decimal('1') <= rate <= Decimal('100000'))
    try:
        expected = int((Decimal(order.amount_clp)*100/rate).quantize(Decimal('1'), rounding=ROUND_HALF_UP))
    except (InvalidOperation, OverflowError, ValueError):
        raise EvidenceError('Importe Sandbox invalido.') from None
    require(expected == a.amount_minor)
    result = {'order_id': str(order.public_id), 'attempt_id': str(a.public_id), 'kind': order.kind,
              'owner_id': str(owner_id), 'status': 'TEST_COMPLETED', 'provider': 'PAYPAL',
              'environment': 'TEST', 'commercial_entitlements_granted': False,
              'amount_clp': order.amount_clp, 'amount_minor': a.amount_minor, 'currency': 'USD',
              'completed_at': order.sandbox_completed_at.isoformat()}
    if order.kind == 'CART':
        require(order.subscription_id is None and order.subscription_snapshot == {})
        rows = order.cart_snapshot
        require(isinstance(rows, list) and bool(rows))
        tracks, ventas, lines = set(), set(), []
        for row in rows:
            require(isinstance(row, dict) and set(row) == {'venta_id','track_id','precio','iva'})
            require(integer(row['venta_id']) and integer(row['track_id']) and
                    integer(row['precio'], 0, 99999999) and integer(row['iva'], 0, 99999999))
            require(row['venta_id'] not in ventas and row['track_id'] not in tracks)
            tracks.add(row['track_id']); ventas.add(row['venta_id'])
            lines.append(dict(row, amount_clp=row['precio'] + row['iva']))
        require(sum(r['amount_clp'] for r in lines) == order.amount_clp)
        result['lines'] = lines
    else:
        require(integer(order.subscription_id) and order.cart_snapshot == [])
        s = order.subscription_snapshot
        keys = {'detalle','descripcion','beneficios','precio','duracion_cantidad','duracion_unidad'}
        optional = {'penalty_policy','artist_policy_acceptance'}
        require(isinstance(s, dict) and keys <= set(s) <= keys | optional
                and ('penalty_policy' in s) == ('artist_policy_acceptance' in s))
        require(isinstance(s['detalle'], str) and bool(s['detalle'].strip())
                and isinstance(s['descripcion'], str) and isinstance(s['beneficios'], list)
                and all(isinstance(b, str) for b in s['beneficios'])
                and integer(s['precio'], 1, 99999999) and s['precio'] == order.amount_clp
                and integer(s['duracion_cantidad'], 1, 32767)
                and s['duracion_unidad'] in ('meses','anios'))
        if 'penalty_policy' in s:
            p, c = s['penalty_policy'], s['artist_policy_acceptance']
            require(isinstance(p, dict) and isinstance(c, dict) and c.get('buyer_id') == owner_id
                    and type(c.get('buyer_id')) is int and isinstance(p.get('digest'), str)
                    and bool(p['digest']) and c.get('digest') == p['digest']
                    and isinstance(p.get('version'), str) and bool(p['version']) and c.get('version') == p['version'])
            try:
                accepted = datetime.fromisoformat(c['accepted_at'])
            except (TypeError, ValueError, KeyError):
                raise EvidenceError('Aceptacion Sandbox invalida.') from None
            require(aware(accepted) and accepted <= order.created_at)
        result['subscription_id'] = order.subscription_id
        result['snapshot'] = deepcopy(s)
    return result


def academic_subscription_state(order, *, now, expiry):
    """Return (active, revoked) from the exact persisted academic order."""
    if not (order.kind == 'SUBSCRIPTION' and order.status == 'TEST_COMPLETED'
            and order.sandbox_completed_at is not None
            and order.sandbox_completed_at <= now):
        return False, False
    from .models import AcademicSubscriptionRefundConfirmation
    revoked = AcademicSubscriptionRefundConfirmation.objects.filter(
        request__order_id=order.pk,
        request__order__buyer_id=order.buyer_id,
        request__order__subscription_id=order.subscription_id,
        created_at__gte=order.sandbox_completed_at,
        created_at__lte=now,
    ).exists()
    return now < expiry and not revoked, revoked


def academic_subscription_is_active(order, *, now, expiry):
    return academic_subscription_state(order, now=now, expiry=expiry)[0]


def academic_orders_for(user, *, now=None):
    """Internal read-only service. Not routed; activation remains blocked by 10J.1."""
    from django.core.exceptions import ValidationError
    from django.utils import timezone
    from beatcloud.academic_sandbox_runtime import academic_runtime_ready
    from .models import PaymentOrder, Usuario
    from .subscription_membership import calculate_subscription_expiry
    if not academic_runtime_ready():
        return []
    if not (user.is_authenticated and user.is_active and Usuario.objects.filter(
            user_id=user.pk, tipo_usu=Usuario.ARTISTA, cuenta_cerrada_en__isnull=True).exists()):
        return []
    now = timezone.now() if now is None else now
    results = []
    orders = PaymentOrder.objects.filter(buyer_id=user.pk, status='TEST_COMPLETED').select_related(
        'sandbox_completed_attempt').order_by('-sandbox_completed_at', '-pk')
    for order in orders.iterator(chunk_size=100):
        try:
            row = verified_test_evidence(order, owner_id=user.pk, now=now)
            order.clean()
            if row['kind'] == 'SUBSCRIPTION':
                terms = row['snapshot']
                expiry = calculate_subscription_expiry(order.sandbox_completed_at,
                    terms['duracion_cantidad'], terms['duracion_unidad'])
                row['expires_at'] = expiry.isoformat()
                row['active'], row['revoked'] = academic_subscription_state(order, now=now, expiry=expiry)
        except (EvidenceError, ValidationError, ValueError, TypeError, KeyError, OverflowError):
            continue
        results.append(row)
    return results


def academic_track_ids(user, *, now=None):
    """Only verified TEST snapshots, never a grant based on cart or client input."""
    return {line['track_id'] for row in academic_orders_for(user, now=now)
            if row['kind'] == 'CART' for line in row['lines']}


def academic_active_plan_ids(user, *, now=None):
    """Only unexpired verified TEST subscription snapshots."""
    return {row['subscription_id'] for row in academic_orders_for(user, now=now)
            if row['kind'] == 'SUBSCRIPTION' and row['active'] is True}
