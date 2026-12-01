"""Private read-only history for the existing academic deployment."""
from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET
from django.views.decorators.vary import vary_on_headers
from beatcloud.academic_sandbox_runtime import academic_runtime_ready
from .models import Usuario
from .paypal_academic_receipts import receipt_rows


@never_cache
@vary_on_headers('Cookie','X-BeatsCloud-Owner')
@require_GET
def receipts_api(request):
    def error(code,status): return JsonResponse({'error':code},status=status)
    if not request.user.is_authenticated:
        return error('AUTHENTICATION_REQUIRED',401)
    if not academic_runtime_ready():
        return error('ACADEMIC_DISABLED',503)
    if request.headers.get('X-BeatsCloud-Owner') != str(request.user.pk):
        return error('ACCOUNT_CHANGED',409)
    if not request.user.is_active or not Usuario.objects.filter(user_id=request.user.pk,
            tipo_usu=Usuario.ARTISTA, cuenta_cerrada_en__isnull=True).exists():
        return error('ACCOUNT_UNAVAILABLE',403)
    if set(request.GET)-{'page'} or len(request.GET.getlist('page'))>1:
        return error('INVALID_QUERY',400)
    raw=request.GET.get('page','1')
    if not raw.isascii() or not raw.isdecimal() or len(raw)>4 or not 1<=int(raw)<=1000:
        return error('INVALID_QUERY',400)
    response=JsonResponse(receipt_rows(request.user,page=int(raw)))
    response['Cache-Control']='private, no-store'
    response['X-Content-Type-Options']='nosniff'
    return response

@never_cache
@vary_on_headers('Cookie','X-BeatsCloud-Owner')
@require_GET
def producer_receipts_api(request):
    from django.utils import timezone
    from .paypal_academic_producer import producer_receipts
    def error(code,status): return JsonResponse({'error':code},status=status)
    if not request.user.is_authenticated:
        return error('AUTHENTICATION_REQUIRED',401)
    if not academic_runtime_ready():
        return error('ACADEMIC_DISABLED',503)
    if request.headers.get('X-BeatsCloud-Owner') != str(request.user.pk):
        return error('ACCOUNT_CHANGED',409)
    profile = Usuario.objects.filter(user_id=request.user.pk, user__is_active=True,
        tipo_usu=Usuario.PRODUCTOR, cuenta_cerrada_en__isnull=True).first()
    if not request.user.is_active or profile is None:
        return error('ACCOUNT_UNAVAILABLE',403)
    if set(request.GET)-{'page'} or len(request.GET.getlist('page'))>1:
        return error('INVALID_QUERY',400)
    raw=request.GET.get('page','1')
    if not raw.isascii() or not raw.isdecimal() or len(raw)>4 or not 1<=int(raw)<=1000:
        return error('INVALID_QUERY',400)
    response=JsonResponse(producer_receipts(profile,page=int(raw),now=timezone.now()))
    response['Cache-Control']='private, no-store'
    response['X-Content-Type-Options']='nosniff'
    return response
