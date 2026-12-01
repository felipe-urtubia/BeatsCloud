"""Acceso privado del productor a reportes y descargos."""
import json

from django.contrib.auth.models import User
from django.db import transaction
from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods

from .models import SubscriptionReport, SubscriptionReportDefense, Usuario
from .subscription_report_origin import report_snapshot


def error(detail, status=400):
    return JsonResponse({"detail": detail}, status=status)


def producer_for(user_id):
    return Usuario.objects.filter(
        user_id=user_id, user__is_active=True,
        tipo_usu=Usuario.PRODUCTOR, cuenta_cerrada_en__isnull=True,
    )


def serialize(report):
    defense = getattr(report, "defense", None)
    snapshot = report_snapshot(report)
    title = snapshot.get("detalle") if isinstance(snapshot, dict) else None
    return {
        "id": report.pk,
        "subscription_title": title if isinstance(title, str) and title.strip() else report.subscription.detalle,
        "reason": report.reason,
        "reason_label": report.get_reason_display(),
        "description": report.description,
        "status": report.status,
        "status_label": report.get_status_display(),
        "resolution": report.resolution,
        "created_at": report.created_at.isoformat(),
        "can_submit_defense": report.status == SubscriptionReport.Status.IN_REVIEW and defense is None,
        "defense": {"description": defense.description, "created_at": defense.created_at.isoformat()} if defense else None,
    }


@never_cache
@require_http_methods(["GET", "POST"])
@csrf_protect
def subscription_defenses_api(request):
    if not request.user.is_authenticated:
        return error("Autenticacion requerida.", 401)
    owner = request.headers.get("X-Report-Owner")
    if owner != str(request.user.pk):
        return error("La identidad de la sesion no coincide.", 409)
    producer = producer_for(request.user.pk).first()
    if producer is None:
        return error("Solo los productores pueden acceder a sus descargos.", 403)
    if request.method == "GET":
        reports = SubscriptionReport.objects.filter(producer_id=producer.pk).select_related(
            "subscription", "payment", "payment_order", "defense"
        )
        return JsonResponse({"owner_id": str(request.user.pk), "reports": [serialize(r) for r in reports]})
    if request.content_type != "application/json":
        return error("Se requiere contenido JSON.", 415)
    raw = request.body
    if len(raw) > 32768:
        return error("Contenido demasiado extenso.", 413)
    try:
        data = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeError):
        return error("JSON invalido.")
    if not isinstance(data, dict) or set(data) != {"report_id", "description"}:
        return error("Campos invalidos.")
    report_id = data["report_id"]
    description = data["description"]
    if type(report_id) is not int or not 1 <= report_id <= 9223372036854775807:
        return error("Reporte invalido.")
    if not isinstance(description, str):
        return error("Descripcion invalida.")
    description = description.strip()
    if not 20 <= len(description) <= 2000 or chr(0) in description:
        return error("Descripcion invalida.")
    try:
        description.encode("utf-8")
    except UnicodeEncodeError:
        return error("Descripcion invalida.")
    with transaction.atomic():
        account = User.objects.select_for_update(no_key=True).filter(pk=request.user.pk, is_active=True).first()
        if account is None:
            return error("Cuenta no disponible.", 403)
        producer = producer_for(account.pk).select_for_update(of=("self",)).first()
        if producer is None:
            return error("Cuenta no disponible.", 403)
        report = SubscriptionReport.objects.select_for_update().filter(pk=report_id, producer_id=producer.pk).first()
        if report is None:
            return error("Reporte no disponible.", 404)
        if report.status != SubscriptionReport.Status.IN_REVIEW:
            return error("El reporte no esta en revision.", 409)
        if SubscriptionReportDefense.objects.filter(report_id=report.pk).exists():
            return error("Ya existe un descargo.", 409)
        SubscriptionReportDefense.objects.create(report=report, description=description)
        return JsonResponse({"owner_id": str(account.pk), "report": serialize(report)}, status=201)
