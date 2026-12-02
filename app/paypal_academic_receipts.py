"""Academic private receipt projections. No commercial license or provider call."""
import hashlib
import hmac
import json
from .paypal_academic_evidence import academic_orders_for


def has_academic_track(user, track_id):
    from .paypal_academic_evidence import academic_track_ids
    return type(track_id) is int and track_id > 0 and track_id in academic_track_ids(user)


def academic_document(row, line, *, key):
    """Sign a deterministic TEST document derived from persisted evidence, not a Licencia row."""
    if (row['kind'] != 'CART' or row['environment'] != 'TEST' or row['provider'] != 'PAYPAL'
            or row['status'] != 'TEST_COMPLETED' or row['commercial_entitlements_granted'] is not False
            or line not in row['lines']):
        raise ValueError('Documento academico invalido.')
    data = dict(version='BC-ACADEMIC-TEST-v1', environment='TEST', provider='PAYPAL',
        owner_id=row['owner_id'], order_id=row['order_id'], attempt_id=row['attempt_id'],
        track_id=line['track_id'], venta_id=line['venta_id'], amount_clp=line['amount_clp'],
        price_clp=line['precio'], tax_clp=line['iva'], order_amount_clp=row['amount_clp'],
        order_amount_minor=row['amount_minor'], completed_at=row['completed_at'])
    payload = json.dumps(data, sort_keys=True, separators=(',', ':')).encode('utf-8')
    signature = hmac.new(key.encode('utf-8'), payload, hashlib.sha256).hexdigest()
    return dict(record_type='academic_test_receipt', verified=True, commercial_validity=False,
        license_code='TEST-'+signature[:24].upper(), verification_hash=signature,
        purchase_reference='PP-TEST-'+row['order_id'], issue_date=row['completed_at'],
        amount_clp=line['amount_clp'], track_id=line['track_id'])


def receipt_rows(user, *, now=None, page=1, page_size=20):
    """Caller authenticates. Paginate orders, not tracks; no provider references or private policy data."""
    from .license_service import _signing_keys
    from .models import Track
    from .r2_visibility import is_media_ready
    rows = academic_orders_for(user, now=now)
    offset = (page-1)*page_size
    selected = rows[offset:offset+page_size+1]
    selected, more = selected[:page_size], len(selected)>page_size
    track_ids = {line['track_id'] for row in selected if row['kind']=='CART' for line in row['lines']}
    tracks = Track.objects.in_bulk(track_ids)
    key = _signing_keys()[0] if track_ids else None
    purchases, subscriptions = [], []
    for row in selected:
        common = {k:row[k] for k in ('order_id','environment','provider','status','completed_at','amount_clp','amount_minor','currency','commercial_entitlements_granted')}
        if row['kind']=='CART':
            for line in row['lines']:
                track = tracks.get(line['track_id'])
                if track is None:
                    continue
                available = is_media_ready(track) and (bool(track.r2_object_key) if track.storage_backend=='r2' else bool(track.track))
                purchases.append(dict(common, track_id=track.pk, title=track.nombre_track,
                    line_amount_clp=line['amount_clp'], download_available=available,
                    document=academic_document(row,line,key=key)))
        else:
            snapshot=row['snapshot']
            subscriptions.append(dict(common, subscription_id=row['subscription_id'], title=snapshot['detalle'],
                expires_at=row['expires_at'], active=row['active'], revoked=row.get('revoked', False),
                duration_count=snapshot['duracion_cantidad'], duration_unit=snapshot['duracion_unidad'],
                benefits=snapshot['beneficios'] if row['active'] else [],
                commercial_validity=False))
    return dict(owner_id=str(user.pk), environment='TEST', page=page, page_size=page_size,
        has_more=more, purchases=purchases, subscriptions=subscriptions)
