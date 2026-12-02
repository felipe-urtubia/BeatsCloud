"""Record pending PayPal obligations only; no refund or charge gateway."""
from types import SimpleNamespace
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from .auth_backends import BeatsCloudModelBackend
from .models import (PaymentOrder, PaymentAttempt, SubscriptionReport, SubscriptionBreachDecision,
                     SubscriptionPaymentContract, PayPalSubscriptionBreachObligation, Usuario)
from .subscription_breach_obligations import historical_terms, register_breach_obligations


@transaction.atomic
def register_paypal_breach_obligations(*, report_id, approver_id):
    actor = User.objects.filter(pk=approver_id, is_staff=True, is_superuser=True, is_active=True).first()
    if actor is None or not BeatsCloudModelBackend().user_can_authenticate(actor):
        raise ValidationError("Administrador no autorizado.")
    report = SubscriptionReport.objects.select_for_update(of=("self",)).filter(pk=report_id).first()
    if (report is None or report.payment_order_id is None or report.payment_id is not None
            or actor.pk in (report.artist.user_id, report.producer.user_id)):
        raise ValidationError("Reporte PayPal no disponible o conflicto de interes.")
    decision = SubscriptionBreachDecision.objects.filter(report=report).first()
    if (report.status != "RESOLVED" or decision is None or report.reviewed_at is None
            or decision.decided_by_id != report.reviewed_by_id
            or not 20 <= len(report.resolution.strip()) <= 2000
            or not 20 <= len(decision.defense_review_note.strip()) <= 2000):
        raise ValidationError("Falta confirmacion administrativa verificable.")
    order = PaymentOrder.objects.select_for_update().get(pk=report.payment_order_id)
    if order.status == "TEST_COMPLETED":
        raise ValidationError("Reporte academico TEST: no genera obligaciones comerciales.")
    if (order.kind != "SUBSCRIPTION" or order.status != "FULFILLED" or order.currency != "CLP"
            or order.buyer_id != report.artist.user_id or order.subscription_id != report.subscription_id
            or report.subscription.user_id != report.producer_id
            or report.artist.tipo_usu != Usuario.ARTISTA or report.producer.tipo_usu != Usuario.PRODUCTOR
            or order.commercial_fulfilled_at is None or order.commercial_fulfilled_at > timezone.now()):
        raise ValidationError("Contrato PayPal no habilitado.")
    attempt = PaymentAttempt.objects.select_for_update().filter(pk=order.commercial_fulfilled_attempt_id, order=order).first()
    if (attempt is None or attempt.provider != "PAYPAL" or attempt.environment != "LIVE"
            or attempt.currency != "USD" or attempt.status != "CAPTURED"
            or attempt.exchange_rate_clp_per_usd is None or not attempt.capture_verified_at
            or not SubscriptionPaymentContract.objects.filter(order=order, attempt=attempt).exists()):
        raise ValidationError("Captura comercial no verificable.")
    # Adapter only for the pure historical-policy validator; never a Webpay model.
    evidence = SimpleNamespace(suscripcion_snapshot=order.subscription_snapshot,
                               user_id=order.buyer_id, timestamp=order.created_at)
    fine, reference = historical_terms(evidence, report.producer_id)
    existing = PayPalSubscriptionBreachObligation.objects.filter(order=order).first()
    if existing:
        if (existing.report_id != report.pk or existing.fine_amount_clp != fine
                or existing.policy_reference != reference or existing.refund_amount_clp != order.amount_clp
                or existing.refund_amount_minor != attempt.amount_minor):
            raise ValidationError("Obligacion existente requiere revision.")
        return existing, False
    row = PayPalSubscriptionBreachObligation(report=report, order=order, approved_by=actor,
        policy_reference=reference, fine_amount_clp=fine, refund_amount_clp=order.amount_clp,
        refund_amount_minor=attempt.amount_minor)
    row.full_clean()
    row.save(force_insert=True)
    return row, True


def register_report_obligations(*, report_id, approver_id):
    if SubscriptionReport.objects.filter(pk=report_id, payment_order__isnull=False).exists():
        return register_paypal_breach_obligations(report_id=report_id, approver_id=approver_id)
    return register_breach_obligations(report_id=report_id, approver_id=approver_id)
