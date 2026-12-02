from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET
from django.views.decorators.vary import vary_on_headers
from .models import Usuario, WebpayTransaction


@never_cache
@vary_on_headers('Cookie', 'X-BeatsCloud-Owner')
@require_GET
def pending_webpay_api(request):
    user = request.user
    if not user.is_authenticated:
        return JsonResponse({'error': 'AUTHENTICATION_REQUIRED'}, status=401)
    if request.headers.get('X-BeatsCloud-Owner') != str(user.pk):
        return JsonResponse({'error': 'ACCOUNT_CHANGED'}, status=409)
    if not user.is_active or not Usuario.objects.filter(
        user_id=user.pk, tipo_usu=Usuario.ARTISTA,
        cuenta_cerrada_en__isnull=True,
    ).exists():
        return JsonResponse({'error': 'ACCOUNT_UNAVAILABLE'}, status=403)
    rows = list(WebpayTransaction.objects.filter(
        user_id=user.pk, archived_for_review=False, fulfilled_at__isnull=True,
        status__in=[WebpayTransaction.ESTADO_PENDIENTE,
                    WebpayTransaction.ESTADO_AUTORIZADO],
    ).order_by('-timestamp', '-pk')[:51])
    # No tokens, session identifiers, card details or external calls.
    response = JsonResponse({'owner_id': str(user.pk), 'has_more': len(rows) > 50,
        'orders': [{'id': row.pk, 'buy_order': row.buy_order,
                    'amount': str(row.amount), 'status': row.status,
                    'kind': 'SUBSCRIPTION' if row.suscripcion_id else 'CART',
                    'created_at': row.timestamp.isoformat()} for row in rows[:50]]})
    response['Cache-Control'] = 'private, no-store'
    response['X-Content-Type-Options'] = 'nosniff'
    return response
