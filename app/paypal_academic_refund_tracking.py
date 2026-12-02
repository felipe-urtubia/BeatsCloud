"""Private read-only academic refund history; no provider operations."""
from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET
from django.utils import timezone
from beatcloud.academic_sandbox_runtime import academic_runtime_ready
from .models import AcademicSubscriptionRefundRequest, Usuario
from .paypal_academic_evidence import verified_test_evidence, EvidenceError


@never_cache
@require_GET
def academic_refunds_api(request):
    def error(status):
        return JsonResponse({"detail": "Consulta academica no disponible."}, status=status)
    if not request.user.is_authenticated:
        return error(401)
    if request.headers.get("X-Report-Owner") != str(request.user.pk):
        return error(409)
    profile = Usuario.objects.filter(user_id=request.user.pk, user__is_active=True,
        cuenta_cerrada_en__isnull=True).first()
    if profile is None or profile.tipo_usu not in (Usuario.ARTISTA, Usuario.PRODUCTOR):
        return error(403)
    role = "artist" if profile.tipo_usu == Usuario.ARTISTA else "producer"
    if request.GET.get("role") != role:
        return error(403)
    raw = request.GET.get("page", "1")
    if not raw.isascii() or not raw.isdecimal() or len(raw) > 5 or not 1 <= int(raw) <= 10000:
        return error(400)
    page = int(raw)
    payload = dict(owner_id=str(request.user.pk), role=role, provider="PAYPAL", environment="TEST",
        simulation=True, page=page, has_more=False, refunds=[])
    if not academic_runtime_ready():
        return JsonResponse(payload)
    scope = {"report__artist_id" if role == "artist" else "report__producer_id": profile.pk}
    qs = AcademicSubscriptionRefundRequest.objects.filter(**scope).select_related(
        "report", "report__artist", "order", "order__sandbox_completed_attempt", "confirmation"
    ).order_by("-report_id", "-pk")
    start = (page-1)*20
    rows = list(qs[start:start+21]); now = timezone.now()
    for row in rows[:20]:
        try:
            proof = verified_test_evidence(row.order, owner_id=row.report.artist.user_id, now=now)
        except (EvidenceError, ValueError, TypeError, KeyError, OverflowError):
            return error(409)
        if (proof["kind"] != "SUBSCRIPTION" or row.report.payment_order_id != row.order_id
            or row.report.subscription_id != row.order.subscription_id
            or row.amount_clp != proof["amount_clp"] or row.amount_minor != proof["amount_minor"]):
            return error(409)
        confirmation = getattr(row, "confirmation", None)
        if confirmation and not row.created_at <= confirmation.created_at <= now:
            return error(409)
        payload["refunds"].append(dict(request_id=row.pk, report_id=row.report_id,
            order_id=str(row.order.public_id), title=proof["snapshot"]["detalle"],
            amount_clp=row.amount_clp, amount_minor=row.amount_minor, currency="USD",
            status="SIMULATED_CONFIRMED" if confirmation else "PENDING",
            requested_at=row.created_at.isoformat(), confirmed_at=confirmation.created_at.isoformat() if confirmation else None))
    payload["has_more"] = len(rows)>20
    return JsonResponse(payload)
