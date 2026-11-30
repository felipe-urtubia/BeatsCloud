"""Read-only, owner-scoped internal evidence. Never calls a payment provider."""
import re

from django.core.exceptions import ValidationError
from django.utils import timezone

from .models import SubscriptionBreachResolution, SubscriptionFinePayment, Usuario, WebpayTransaction
from .subscription_breach_obligations import historical_terms


def _valid_origin(payment):
    return (payment.payment_environment in ("TEST", "LIVE")
            and bool(re.fullmatch(r"[0-9a-f]{64}", payment.payment_merchant_fingerprint or "")))


def _receipt(row, kind, amount, confirmed_at):
    return {
        "reference": f"BC-{kind.upper()}-{row.pk}",
        "kind": kind,
        "resolution_id": row.pk,
        "amount_clp": amount,
        "currency": "CLP",
        "environment": row.payment.payment_environment,
        "confirmed_at": confirmed_at.isoformat(),
        "evidence_type": "INTERNAL_PROVIDER_CONFIRMATION",
        "bank_settlement_verified": False,
    }


def _contract_valid(row):
    payment, report = row.payment, row.report
    if (not _valid_origin(payment) or payment.archived_for_review
        or payment.status != WebpayTransaction.ESTADO_AUTORIZADO
        or not payment.fulfilled_at or not payment.timestamp <= payment.fulfilled_at <= timezone.now()
        or payment.pk != report.payment_id or payment.user_id != report.artist.user_id
        or payment.suscripcion_id != report.subscription_id
        or report.subscription.user_id != report.producer_id
        or payment.amount != row.refund_amount_clp):
        return False
    try:
        amount, reference = historical_terms(payment, report.producer_id)
    except ValidationError:
        return False
    return amount == row.fine_amount_clp and reference == row.policy_reference


def _fine_receipt(row):
    attempt = SubscriptionFinePayment.objects.filter(resolution=row, status="AUTHORIZED").first()
    if (attempt is None or attempt.payer_id != row.report.producer.user_id
        or attempt.amount_clp != row.fine_amount_clp
        or attempt.payment_environment != row.payment.payment_environment
        or attempt.payment_merchant_fingerprint != row.payment.payment_merchant_fingerprint
        or not attempt.webpay_token or not attempt.provider_authorization_code
        or not attempt.authorized_at or attempt.authorized_at != row.fine_confirmed_at
        or not attempt.created_at <= attempt.authorized_at <= timezone.now()
        or row.fine_reference != f"webpay-fine:{attempt.pk}"):
        return None
    return _receipt(row, "fine", attempt.amount_clp, attempt.authorized_at)


def _refund_receipt(row):
    ref = row.refund_reference
    if (not row.refund_confirmed_at
        or not row.payment.timestamp <= row.refund_confirmed_at <= timezone.now()
        or not re.fullmatch(r"attempt:[0-9a-f]{32}:actor:[1-9][0-9]*:(NULLIFIED|REVERSED)(:review:[1-9][0-9]*)?", ref or "")):
        return None
    return _receipt(row, "refund", row.refund_amount_clp, row.refund_confirmed_at)


def economic_evidence(*, resolution_id, owner_id):
    """Return only the caller's side. Internal service, not a bank receipt."""
    if (type(resolution_id) is not int or not 1 <= resolution_id <= 9223372036854775807
        or type(owner_id) is not int or not 1 <= owner_id <= 9223372036854775807):
        raise ValidationError("Operacion no disponible.")
    profile = Usuario.objects.filter(user_id=owner_id, user__is_active=True,
        cuenta_cerrada_en__isnull=True).first()
    if profile is None:
        raise ValidationError("Operacion no disponible.")
    qs = SubscriptionBreachResolution.objects.select_related(
        "payment", "report__artist", "report__producer", "report__subscription")
    if profile.tipo_usu == Usuario.PRODUCTOR:
        row = qs.filter(pk=resolution_id, report__producer_id=profile.pk).first()
        kind = "fine"
    elif profile.tipo_usu == Usuario.ARTISTA:
        row = qs.filter(pk=resolution_id, report__artist_id=profile.pk).first()
        kind = "refund"
    else:
        row = None
    if row is None:
        raise ValidationError("Operacion no disponible.")
    status = row.fine_status if kind == "fine" else row.refund_status
    amount = row.fine_amount_clp if kind == "fine" else row.refund_amount_clp
    receipt = None
    if status == "CONFIRMED":
        if _contract_valid(row):
            receipt = _fine_receipt(row) if kind == "fine" else _refund_receipt(row)
        if receipt is None:
            status = "REVIEW_REQUIRED"
    return {
        "resolution_id": row.pk, "kind": kind, "amount_clp": amount,
        "currency": "CLP", "environment": row.payment.payment_environment,
        "status": status, "receipt": receipt,
    }
