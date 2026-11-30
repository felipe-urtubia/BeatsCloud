"""Read-only economic reconciliation queue for trusted host operators."""
from datetime import timedelta

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.utils import timezone

from .auth_backends import BeatsCloudModelBackend
from .models import SubscriptionBreachResolution, SubscriptionFinePayment
from .subscription_economic_evidence import _contract_valid, _fine_receipt, _refund_receipt
from .webpay_payment_origin import allows_payment_operation
from .webpay_reconciliation import STATUS_QUERY_WINDOW

MAX_ID = 9223372036854775807


def reconciliation_page(*, actor_id, after_id=0, limit=50):
    if (type(actor_id) is not int or not 1 <= actor_id <= MAX_ID
        or type(after_id) is not int or not 0 <= after_id <= MAX_ID
        or type(limit) is not int or not 1 <= limit <= 100):
        raise ValidationError("Parametros de conciliacion invalidos.")
    actor = User.objects.filter(pk=actor_id, is_active=True, is_staff=True,
                                is_superuser=True).first()
    if actor is None or not BeatsCloudModelBackend().user_can_authenticate(actor):
        raise ValidationError("Administrador no autorizado.")
    rows = list(SubscriptionBreachResolution.objects.filter(pk__gt=after_id)
        .exclude(report__artist__user_id=actor_id)
        .exclude(report__producer__user_id=actor_id)
        .select_related("payment", "report__artist", "report__producer", "report__subscription")
        .order_by("pk")[:limit + 1])
    more = len(rows) > limit
    rows = rows[:limit]
    attempts = {a.resolution_id: a for a in SubscriptionFinePayment.objects.filter(
        resolution_id__in=[r.pk for r in rows]).exclude(status="CANCELLED")}
    now = timezone.now()
    return {"read_only": True, "items": [_entry(r, attempts.get(r.pk), now) for r in rows],
            "next_after_id": rows[-1].pk if more else None}


def _entry(row, attempt, now):
    payment = row.payment
    fine, refund = [], []
    valid = _contract_valid(row)
    if not valid:
        fine.append("CONTRACT_EVIDENCE_INVALID")
        refund.append("CONTRACT_EVIDENCE_INVALID")
    if row.fine_status == "CONFIRMED":
        if not valid or _fine_receipt(row) is None:
            fine.append("CONFIRMATION_EVIDENCE_INVALID")
    else:
        fine.append("FINE_NOT_CONFIRMED")
        if not allows_payment_operation(payment):
            fine.append("ORIGINAL_ORIGIN_NOT_AVAILABLE")
        if attempt is None:
            if row.fine_status == "REVIEW_REQUIRED":
                fine.append("ACTIVE_ATTEMPT_MISSING")
        else:
            if (attempt.payer_id != row.report.producer.user_id
                or attempt.amount_clp != row.fine_amount_clp
                or attempt.payment_environment != payment.payment_environment
                or attempt.payment_merchant_fingerprint != payment.payment_merchant_fingerprint):
                fine.append("ATTEMPT_IDENTITY_INVALID")
            if not attempt.webpay_token:
                fine.append("TOKEN_MISSING_MANUAL_REVIEW")
            if now - attempt.created_at >= STATUS_QUERY_WINDOW:
                fine.append("STATUS_WINDOW_EXPIRED_MANUAL_REVIEW")
            if attempt.status == "AUTHORIZED":
                fine.append("AUTHORIZED_ATTEMPT_NOT_RECORDED")
            elif attempt.status == "REVIEW_REQUIRED":
                fine.append("ATTEMPT_OUTCOME_UNCERTAIN")
            elif now - attempt.updated_at >= timedelta(minutes=15):
                fine.append("STALE_ATTEMPT")
    if row.refund_status == "CONFIRMED":
        if not valid or _refund_receipt(row) is None:
            refund.append("CONFIRMATION_EVIDENCE_INVALID")
    else:
        refund.append("REFUND_NOT_CONFIRMED")
        if not allows_payment_operation(payment):
            refund.append("ORIGINAL_ORIGIN_NOT_AVAILABLE")
        if not payment.webpay_token:
            refund.append("TOKEN_MISSING_MANUAL_REVIEW")
        if now - payment.timestamp >= STATUS_QUERY_WINDOW:
            refund.append("STATUS_WINDOW_EXPIRED_MANUAL_REVIEW")
        if row.refund_status == "REVIEW_REQUIRED":
            refund.append("REFUND_OUTCOME_UNCERTAIN")
        elif row.refund_status == "PROCESSING" and now - row.updated_at >= timedelta(minutes=15):
            refund.append("STALE_REFUND")
    return {"resolution_id": row.pk, "environment": payment.payment_environment,
            "fine": {"status": row.fine_status, "amount_clp": row.fine_amount_clp,
                     "attempt_id": attempt.pk if attempt else None,
                     "attempt_status": attempt.status if attempt else None, "reasons": fine},
            "refund": {"status": row.refund_status, "amount_clp": row.refund_amount_clp,
                       "reasons": refund}}
