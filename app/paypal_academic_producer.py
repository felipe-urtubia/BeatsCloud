"""Read-only TEST records, restricted to the producer's current catalog."""
from .paypal_academic_evidence import verified_test_evidence, EvidenceError, academic_subscription_state


def producer_projection(row, *, tracks, plans, exact_sale):
    if (row['environment'] != 'TEST' or row['provider'] != 'PAYPAL'
            or row['status'] != 'TEST_COMPLETED' or row['commercial_entitlements_granted'] is not False):
        raise ValueError('Evidencia no academica.')
    common = dict(order_id=row['order_id'], environment='TEST', provider='PAYPAL',
                  status='TEST_COMPLETED', completed_at=row['completed_at'], commercial_validity=False)
    sales, memberships = [], []
    if row['kind'] == 'CART':
        for line in row['lines']:
            if line['track_id'] in tracks and exact_sale(line):
                sales.append(dict(common, track_id=line['track_id'], title=tracks[line['track_id']],
                    amount_clp=line['amount_clp']))
    elif row['kind'] == 'SUBSCRIPTION' and row['subscription_id'] in plans:
        memberships.append(dict(common, subscription_id=row['subscription_id'], title=row['snapshot']['detalle'],
            amount_clp=row['amount_clp'], expires_at=row['expires_at'], active=row['active'],
            revoked=row.get('revoked', False)))
    return sales, memberships


def producer_receipts(profile, *, page, now):
    from django.db.models import Q
    from django.core.exceptions import ValidationError
    from .models import PaymentOrder, Track, Suscripcion, Venta, Usuario
    from .subscription_membership import calculate_subscription_expiry
    from beatcloud.academic_sandbox_runtime import academic_runtime_ready
    if not academic_runtime_ready() or profile.tipo_usu != Usuario.PRODUCTOR:
        raise ValueError('Cuenta no habilitada.')
    tracks = dict(Track.objects.filter(usuario_id=profile.pk).values_list('pk','nombre_track'))
    plans = set(Suscripcion.objects.filter(user_id=profile.pk).values_list('pk',flat=True))
    # Only orders referring to the authenticated producer's current catalog.
    scope = Q(kind='SUBSCRIPTION', subscription_id__in=plans)
    for track_id in tracks:
        scope |= Q(kind='CART', cart_snapshot__contains=[{'track_id':track_id}])
    size = 20
    offset = (page-1)*size
    orders = PaymentOrder.objects.filter(scope, status='TEST_COMPLETED', sandbox_completed_at__lte=now).select_related(
        'sandbox_completed_attempt', 'buyer').order_by('-sandbox_completed_at','-pk')
    batch = list(orders[offset:offset+size+1])
    sales, memberships = [], []
    for order in batch[:size]:
        try:
            row = verified_test_evidence(order, owner_id=order.buyer_id, now=now)
            order.clean()
            if row['kind'] == 'SUBSCRIPTION':
                snapshot = row['snapshot']
                expiry = calculate_subscription_expiry(order.sandbox_completed_at, snapshot['duracion_cantidad'], snapshot['duracion_unidad'])
                active, revoked = academic_subscription_state(order, now=now, expiry=expiry)
                row.update(expires_at=expiry.isoformat(), active=active, revoked=revoked)
            def exact_sale(line):
                return Venta.objects.filter(pk=line['venta_id'], usuario_id__user_id=order.buyer_id,
                    track_id=line['track_id'], track__usuario_id=profile.pk,
                    precio=line['precio'], iva=line['iva'], precio_total=line['amount_clp'], completada=True).exists()
            a,b = producer_projection(row,tracks=tracks,plans=plans,exact_sale=exact_sale)
            # Only the verified producer's own rows, never email or provider identifiers.
            buyer = order.buyer.get_username()
            for sale in a:
                sale['buyer_username'] = buyer
            for membership in b:
                snapshot = row['snapshot']
                membership.update(buyer_username=buyer,
                    duration_count=snapshot['duracion_cantidad'], duration_unit=snapshot['duracion_unidad'],
                    description=snapshot['descripcion'], benefits=snapshot['beneficios'])
        except (EvidenceError, ValidationError, ValueError, TypeError, KeyError, OverflowError):
            continue
        sales.extend(a); memberships.extend(b)
    return dict(owner_id=str(profile.user_id), environment='TEST', page=page, page_size=size,
        has_more=len(batch)>size, sales=sales, subscriptions=memberships)
