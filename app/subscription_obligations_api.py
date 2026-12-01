"""Private, read-only financial obligations for subscription reports."""
from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET
from django.views.decorators.vary import vary_on_headers
from .models import Usuario, SubscriptionBreachResolution
from .paypal_subscription_obligations_read import paypal_obligations_page

@never_cache
@vary_on_headers("Cookie", "X-Report-Owner")
@require_GET
def subscription_obligations_api(request):
    if not request.user.is_authenticated:
        return JsonResponse({"detail": "Autenticacion requerida."}, status=401)
    owner = request.user.pk
    if request.headers.get("X-Report-Owner") != str(owner):
        return JsonResponse({"detail": "Identidad no verificable."}, status=409)
    profile = Usuario.objects.filter(user_id=owner, user__is_active=True,
        cuenta_cerrada_en__isnull=True).first()
    if profile is None or profile.tipo_usu not in (Usuario.ARTISTA, Usuario.PRODUCTOR):
        return JsonResponse({"detail": "Cuenta no habilitada."}, status=403)
    provider = request.GET.get("provider", "webpay")
    if provider not in ("webpay", "paypal") or len(request.GET.getlist("provider")) > 1:
        return JsonResponse({"detail": "Proveedor invalido."}, status=400)
    raw = request.GET.get("page", "1")
    if (set(request.GET) - {"page", "provider"} or len(request.GET.getlist("page")) > 1
            or not raw.isascii() or not raw.isdigit() or len(raw) > 4
            or not 1 <= int(raw) <= 1000):
        return JsonResponse({"detail": "Pagina invalida."}, status=400)
    page = int(raw)
    producer = profile.tipo_usu == Usuario.PRODUCTOR
    if provider == "paypal":
        result, has_more = paypal_obligations_page(profile=profile, producer=producer, page=page)
        return JsonResponse({"owner_id": str(owner), "role": "producer" if producer else "artist",
            "provider": "PAYPAL", "page": page, "has_more": has_more, "obligations": result})
    scope = {"report__producer_id" if producer else "report__artist_id": profile.pk}
    records = SubscriptionBreachResolution.objects.filter(**scope).select_related(
        "payment", "report").order_by("-created_at", "-pk")
    start = (page - 1) * 20
    rows = list(records[start:start+21])
    result = []
    for row in rows[:20]:
        snapshot = row.payment.suscripcion_snapshot
        title = snapshot.get("detalle") if isinstance(snapshot, dict) else None
        item = {"resolution_id": row.pk, "report_id": row.report_id, "transaction_id": row.payment_id,
            "title": title if isinstance(title, str) and title.strip() else "Plan #" + str(row.report.subscription_id),
            "refund_amount_clp": row.refund_amount_clp, "refund_status": row.refund_status,
            "refund_confirmed_at": row.refund_confirmed_at.isoformat() if row.refund_confirmed_at else None}
        if producer:
            item.update(fine_amount_clp=row.fine_amount_clp, fine_status=row.fine_status,
                fine_confirmed_at=row.fine_confirmed_at.isoformat() if row.fine_confirmed_at else None)
        result.append(item)
    return JsonResponse({"owner_id": str(owner), "role": "producer" if producer else "artist",
        "page": page, "has_more": len(rows) > 20, "obligations": result})
