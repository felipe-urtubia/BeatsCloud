"""Confirm a local academic simulation. No payment provider or entitlement writes."""
from django.core.exceptions import ValidationError
from django.db import transaction
from beatcloud.academic_sandbox_runtime import academic_runtime_ready
from .models import AcademicSubscriptionRefundRequest, AcademicSubscriptionRefundConfirmation
from .paypal_academic_refund_requests import register_academic_refund_request


@transaction.atomic
def confirm_academic_refund(*, request_id, actor_id):
    if not academic_runtime_ready():
        raise ValidationError("Entorno academico no habilitado.")
    pending = AcademicSubscriptionRefundRequest.objects.filter(pk=request_id).first()
    if pending is None:
        raise ValidationError("Solicitud academica no disponible.")
    # Reuse the validated, idempotent registration path. It locks report then order.
    validated, created = register_academic_refund_request(report_id=pending.report_id, approver_id=actor_id)
    if created or validated.pk != pending.pk:
        raise ValidationError("Solicitud academica inconsistente.")
    previous = AcademicSubscriptionRefundConfirmation.objects.filter(request_id=pending.pk).first()
    if previous is not None:
        return previous, False
    return AcademicSubscriptionRefundConfirmation.objects.create(request=pending, confirmed_by_id=actor_id), True
