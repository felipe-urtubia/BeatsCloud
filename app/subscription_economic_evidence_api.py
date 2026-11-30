"""Authenticated, owner-scoped economic evidence endpoint; read only."""
from django.core.exceptions import ValidationError
from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET
from django.views.decorators.vary import vary_on_headers

from .subscription_economic_evidence import economic_evidence


@never_cache
@vary_on_headers("Cookie", "X-Report-Owner")
@require_GET
def subscription_economic_evidence_api(request):
    if not request.user.is_authenticated:
        return JsonResponse({"detail": "Autenticacion requerida."}, status=401)
    owner = request.user.pk
    if request.headers.get("X-Report-Owner") != str(owner):
        return JsonResponse({"detail": "Identidad de sesion no verificable."}, status=409)
    raw = request.GET.get("resolution_id", "")
    if (set(request.GET) != {"resolution_id"}
        or len(request.GET.getlist("resolution_id")) != 1
        or not raw.isascii() or not raw.isdigit() or len(raw) > 19
        or not 1 <= int(raw) <= 9223372036854775807):
        return JsonResponse({"detail": "Resolucion invalida."}, status=400)
    try:
        evidence = economic_evidence(resolution_id=int(raw), owner_id=owner)
    except ValidationError:
        return JsonResponse({"detail": "Operacion no disponible."}, status=404)
    return JsonResponse({"owner_id": str(owner), **evidence})
