"""Academic report origin only. Never creates commercial obligations."""
from django.core.exceptions import ValidationError
from .models import PaymentOrder, Usuario
from .paypal_academic_evidence import EvidenceError, verified_test_evidence
from .subscription_membership import calculate_subscription_expiry
from beatcloud.academic_sandbox_runtime import academic_runtime_ready


def academic_report_order(*, buyer_id, subscription_id, now):
    # Called inside the existing buyer-locked report transaction.
    if not academic_runtime_ready():
        return None
    orders = (PaymentOrder.objects.filter(
        buyer_id=buyer_id, subscription_id=subscription_id,
        subscription__user__tipo_usu=Usuario.PRODUCTOR,
        kind="SUBSCRIPTION", status="TEST_COMPLETED",
    ).select_related("sandbox_completed_attempt", "subscription__user")
        .select_for_update(of=("self",)).order_by("-sandbox_completed_at", "-pk"))
    for order in orders.iterator(chunk_size=100):
        try:
            row = verified_test_evidence(order, owner_id=buyer_id, now=now)
            order.clean()
            terms = row["snapshot"]
            # Expired valid contracts can be reported, like standard reports.
            calculate_subscription_expiry(order.sandbox_completed_at,
                terms["duracion_cantidad"], terms["duracion_unidad"])
        except (EvidenceError, ValidationError, ValueError, TypeError, KeyError, OverflowError):
            continue
        return order
    return None
