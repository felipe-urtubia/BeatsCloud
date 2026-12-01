"""Private read-only fine payment receipt; no provider calls or settlement assertion."""
from django.core.exceptions import ValidationError
from django.utils import timezone
from .models import PayPalSubscriptionFineCapture, Usuario


def paypal_fine_receipt(*, obligation_id, payer_id):
    if any(type(v) is not int or not 1 <= v <= 9223372036854775807 for v in (obligation_id, payer_id)):
        raise ValidationError("Comprobante no disponible.")
    profile = Usuario.objects.filter(user_id=payer_id, user__is_active=True, tipo_usu=Usuario.PRODUCTOR,
                                     cuenta_cerrada_en__isnull=True).first()
    if profile is None:
        raise ValidationError("Comprobante no disponible.")
    row = PayPalSubscriptionFineCapture.objects.select_related(
        "order__intent__reservation__obligation__report").filter(
        order__intent__reservation__obligation_id=obligation_id,
        order__intent__reservation__obligation__report__producer_id=profile.pk,
        order__intent__reservation__payer_id=payer_id, status="CONFIRMED", verified_at__lte=timezone.now(),
    ).first()
    if row is None or not row.capture_reference or not row.verified_at or row.verified_at < row.created_at:
        raise ValidationError("Comprobante no disponible.")
    intent = row.order.intent
    reservation = intent.reservation
    obligation = reservation.obligation
    if (row.order.status != "PENDING" or not row.order.provider_reference or intent.currency != "USD"
        or intent.amount_clp != reservation.amount_clp or intent.amount_clp != obligation.fine_amount_clp
        or obligation.report.status != "RESOLVED"):
        raise ValidationError("Comprobante no disponible.")
    return dict(reference=f"BC-PAYPAL-FINE-{row.pk}", provider="PAYPAL", obligation_id=obligation.pk,
        report_id=obligation.report_id, amount_clp=intent.amount_clp, amount_minor=intent.amount_minor,
        currency="USD", rate_clp_per_usd=str(intent.rate_clp_per_usd), confirmed_at=row.verified_at.isoformat(),
        evidence_type="INTERNAL_PROVIDER_CONFIRMATION", bank_settlement_verified=False)
