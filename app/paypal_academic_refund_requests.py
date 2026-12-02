"""Register a pending simulated refund; no provider gateway, no money movement."""
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from beatcloud.academic_sandbox_runtime import academic_runtime_ready
from .models import AcademicSubscriptionRefundRequest, PaymentOrder, SubscriptionReport, SubscriptionBreachDecision, Usuario
from .paypal_academic_evidence import EvidenceError, verified_test_evidence


@transaction.atomic
def register_academic_refund_request(*, report_id, approver_id):
    if not academic_runtime_ready():
        raise ValidationError("Entorno academico no habilitado.")
    actor = get_user_model().objects.filter(pk=approver_id, is_staff=True, is_superuser=True, is_active=True).first()
    report = SubscriptionReport.objects.select_for_update(of=("self",)).filter(pk=report_id).first()
    if actor is None or report is None or actor.pk in (report.artist.user_id, report.producer.user_id):
        raise ValidationError("Reporte o administrador no autorizado.")
    decision = SubscriptionBreachDecision.objects.filter(report=report).first()
    if (report.payment_order_id is None or report.payment_id is not None or report.status != "RESOLVED"
        or decision is None or decision.decided_by_id != report.reviewed_by_id or report.reviewed_at is None
        or not 20 <= len(report.resolution.strip()) <= 2000 or not 20 <= len(decision.defense_review_note.strip()) <= 2000):
        raise ValidationError("Se requiere incumplimiento confirmado y orden academica.")
    order = PaymentOrder.objects.select_for_update(of=("self",)).select_related("sandbox_completed_attempt").get(pk=report.payment_order_id)
    if (order.kind != "SUBSCRIPTION" or order.subscription_id != report.subscription_id
        or report.subscription.user_id != report.producer_id or report.artist.tipo_usu != Usuario.ARTISTA
        or report.producer.tipo_usu != Usuario.PRODUCTOR):
        raise ValidationError("Origen de la solicitud invalido.")
    try:
        row = verified_test_evidence(order, owner_id=report.artist.user_id, now=timezone.now())
        order.clean()
    except (EvidenceError, ValidationError, TypeError, ValueError, KeyError, OverflowError):
        raise ValidationError("Evidencia academica invalida.") from None
    previous = AcademicSubscriptionRefundRequest.objects.filter(order=order).first()
    if previous is not None:
        if previous.report_id != report.pk:
            raise ValidationError("Ya existe una solicitud academica para esta orden.")
        return previous, False
    request = AcademicSubscriptionRefundRequest.objects.create(report=report, order=order, approved_by=actor,
        amount_clp=row["amount_clp"], amount_minor=row["amount_minor"])
    return request, True
