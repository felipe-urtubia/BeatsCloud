"""Provider-specific private read model; never writes or invokes a gateway."""
from django.core.exceptions import ValidationError
from django.utils import timezone
from .models import PayPalSubscriptionBreachObligation
from .subscription_membership import paypal_refund_confirmed_at
from .paypal_subscription_fine_receipt import paypal_fine_receipt


def paypal_obligations_page(*, profile, producer, page):
    scope = {"report__producer_id" if producer else "report__artist_id": profile.pk}
    qs = PayPalSubscriptionBreachObligation.objects.filter(**scope).select_related(
        "order", "report", "refund_attempt__execution",
        "fine_reservation__payment_intent__provider_order__capture_execution",
    ).order_by("-created_at", "-pk")
    start = (page - 1) * 20
    rows = list(qs[start:start+21])
    now = timezone.now()
    result = []
    for row in rows[:20]:
        order = row.order
        title = order.subscription_snapshot.get("detalle") if isinstance(order.subscription_snapshot, dict) else None
        reservation = getattr(row, "refund_attempt", None)
        execution = getattr(reservation, "execution", None)
        confirmed = paypal_refund_confirmed_at(order, now)
        refund_status = execution.status if execution else "PENDING"
        if refund_status == "CONFIRMED" and confirmed is None:
            refund_status = "REVIEW_REQUIRED"
        refund_receipt = None
        if not producer and confirmed is not None and refund_status == "CONFIRMED":
            refund_receipt = {"reference": f"BC-PAYPAL-REFUND-{execution.pk}",
                "provider": "PAYPAL", "obligation_id": row.pk, "report_id": row.report_id,
                "amount_clp": row.refund_amount_clp, "amount_minor": row.refund_amount_minor,
                "currency": "USD", "confirmed_at": confirmed.isoformat(),
                "evidence_type": "INTERNAL_PROVIDER_CONFIRMATION", "bank_settlement_verified": False}
        item = {"provider": "PAYPAL", "obligation_id": row.pk, "report_id": row.report_id,
            "order_id": str(order.public_id),
            "title": title if isinstance(title, str) and title.strip() else "Plan #" + str(row.report.subscription_id),
            "refund_amount_clp": row.refund_amount_clp, "refund_amount_minor": row.refund_amount_minor,
            "refund_currency": "USD", "refund_status": refund_status,
            "refund_confirmed_at": confirmed.isoformat() if confirmed is not None and refund_status == "CONFIRMED" else None}
        if not producer:
            item["refund_receipt"] = refund_receipt
        else:
            fine = getattr(row, "fine_reservation", None)
            intent = getattr(fine, "payment_intent", None)
            provider_order = getattr(intent, "provider_order", None)
            capture = getattr(provider_order, "capture_execution", None)
            state = capture.status if capture else (provider_order.status if provider_order else "PENDING")
            if state == "STARTING":
                state = "PROCESSING"
            receipt = None
            if state == "CONFIRMED":
                try:
                    receipt = paypal_fine_receipt(obligation_id=row.pk, payer_id=profile.user_id)
                except ValidationError:
                    state = "REVIEW_REQUIRED"
            item.update(fine_amount_clp=row.fine_amount_clp, fine_status=state,
                fine_confirmed_at=receipt["confirmed_at"] if receipt else None,
                fine_receipt=receipt)
        result.append(item)
    return result, len(rows) > 20
