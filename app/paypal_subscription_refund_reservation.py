"""Reserve a refund locally. No network, provider confirmation or membership changes."""
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from .models import PayPalSubscriptionBreachObligation, PayPalSubscriptionRefundAttempt
from .paypal_subscription_breach_obligations import register_paypal_breach_obligations


@transaction.atomic
def reserve_paypal_subscription_refund(*, obligation_id, actor_id):
    if getattr(settings, "PAYPAL_SUBSCRIPTION_REFUND_RESERVATION_ENABLED", False) is not True:
        raise ValidationError("Reserva de devoluciones PayPal deshabilitada.")
    if any(type(v) is not int or not 1 <= v <= 9223372036854775807 for v in (obligation_id, actor_id)):
        raise ValidationError("Operacion no disponible.")
    seed = PayPalSubscriptionBreachObligation.objects.filter(pk=obligation_id).first()
    if seed is None:
        raise ValidationError("Obligacion no disponible.")
    # Preserve established report -> order -> capture lock ordering.
    obligation, created = register_paypal_breach_obligations(report_id=seed.report_id, approver_id=actor_id)
    if created or obligation.pk != seed.pk:
        raise ValidationError("Obligacion inconsistente.")
    obligation = PayPalSubscriptionBreachObligation.objects.select_for_update().get(pk=obligation.pk)
    capture = obligation.order.commercial_fulfilled_attempt
    if (capture is None or capture.amount_minor != obligation.refund_amount_minor
            or capture.currency != "USD" or capture.environment != "LIVE"):
        raise ValidationError("Importe original no verificable.")
    existing = PayPalSubscriptionRefundAttempt.objects.filter(obligation=obligation).first()
    if existing is not None:
        if existing.capture_id != capture.pk or existing.amount_minor != capture.amount_minor:
            raise ValidationError("Reserva existente requiere revision.")
        return existing, False
    row = PayPalSubscriptionRefundAttempt(obligation=obligation, capture=capture,
        reserved_by_id=actor_id, amount_minor=obligation.refund_amount_minor)
    row.full_clean()
    row.save(force_insert=True)
    return row, True
