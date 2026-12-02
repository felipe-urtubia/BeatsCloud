"""Academic TEST cart and membership projections. No LIVE fulfillment."""
from datetime import datetime
from .paypal_academic_evidence import academic_orders_for, verified_test_evidence


def verified_cart_lines(order, *, buyer_id, now):
    row = verified_test_evidence(order, owner_id=buyer_id, now=now)
    return row['lines'] if row['kind'] == 'CART' else []


def close_academic_cart(order, *, buyer_id, now):
    """Caller holds buyer/order locks and transaction; only exact reserved rows."""
    from .models import Venta, Usuario
    lines = verified_cart_lines(order, buyer_id=buyer_id, now=now)
    for line in lines:
        Venta.objects.filter(pk=line['venta_id'], usuario_id__user_id=buyer_id,
            usuario_id__tipo_usu=Usuario.ARTISTA, track_id=line['track_id'],
            precio=line['precio'], iva=line['iva'], precio_total=line['amount_clp'],
            completada=False).update(completada=True)


def periods_from_evidence(rows):
    periods = {}
    for row in rows:
        if row['kind'] != 'SUBSCRIPTION':
            continue
        plan_id = row['subscription_id']
        snapshot = row['snapshot']
        start = datetime.fromisoformat(row['completed_at'])
        expiry = datetime.fromisoformat(row['expires_at'])
        period = dict(starts_at=start, expires_at=expiry, active=row['active'] is True,
            duration_count=snapshot['duracion_cantidad'], duration_unit=snapshot['duracion_unidad'],
            contract=snapshot, amount_clp=str(row['amount_clp']), environment='TEST', provider='PAYPAL',
            revoked=row.get('revoked', False))
        if plan_id not in periods or start > periods[plan_id]['starts_at']:
            periods[plan_id] = period
    return periods


def academic_periods(user_id, now, plan_id=None):
    from beatcloud.academic_sandbox_runtime import academic_runtime_ready
    if not academic_runtime_ready():
        return {}
    from django.contrib.auth import get_user_model
    user = get_user_model().objects.filter(pk=user_id, is_active=True).first()
    if user is None:
        return {}
    periods = periods_from_evidence(academic_orders_for(user, now=now))
    return periods if plan_id is None else {k:v for k,v in periods.items() if k == plan_id}


def merge_periods(existing, extra):
    """Preserve historical provider results; choose most recent valid payment."""
    for plan_id, period in extra.items():
        if plan_id not in existing or period['starts_at'] > existing[plan_id]['starts_at']:
            existing[plan_id] = period
    return existing
