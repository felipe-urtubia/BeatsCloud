"""Internal preparation of PayPal subscription contracts, without entitlement delivery."""
from copy import deepcopy
from decimal import Decimal, ROUND_HALF_UP
import re
from uuid import UUID

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from .models import PaymentAttempt, PaymentOrder
from .payment_orders import PaymentOrderError, _lock_artist
from .payment_checkout_conflicts import CheckoutConflict, require_no_unresolved_webpay
from .subscription_membership import calculate_subscription_expiry, has_active_subscription


def subscription_contract_terms(order, starts_at):
    """Read original terms only. Dates are prospective, not entitlement evidence."""
    if order.kind != "SUBSCRIPTION" or not timezone.is_aware(starts_at):
        raise PaymentOrderError("Contrato no disponible.")
    try:
        order.clean()
        snapshot = deepcopy(order.subscription_snapshot)
        if any(not isinstance(item, str) for item in snapshot["beneficios"]):
            raise ValueError("Invalid benefits")
        if "penalty_policy" in snapshot:
            policy = snapshot["penalty_policy"]
            consent = snapshot["artist_policy_acceptance"]
            if not isinstance(policy, dict) or not isinstance(consent, dict):
                raise ValueError("Invalid policy evidence")
            accepted_at = parse_datetime(consent["accepted_at"])
            if (type(consent["buyer_id"]) is not int
                or consent["buyer_id"] != order.buyer_id
                or not isinstance(policy["digest"], str)
                or not policy["digest"]
                or consent["digest"] != policy["digest"]
                or consent["version"] != policy["version"]
                or accepted_at is None
                or not timezone.is_aware(accepted_at)
                or accepted_at > order.created_at):
                raise ValueError("Invalid policy consent")
        expiry = calculate_subscription_expiry(
            starts_at, snapshot["duracion_cantidad"], snapshot["duracion_unidad"]
        )
    except (ValidationError, ValueError, TypeError, KeyError, OverflowError) as exc:
        raise PaymentOrderError("Condiciones contractuales invalidas.") from exc
    return {"contract": snapshot, "prospective_starts_at": starts_at.isoformat(),
            "prospective_expires_at": expiry.isoformat()}


@transaction.atomic
def prepare_paypal_subscription(*, buyer_id, attempt_id):
    """Validate persisted evidence; never activate or close a membership."""
    if not isinstance(attempt_id, UUID):
        raise PaymentOrderError("Intento no disponible.")
    _lock_artist(buyer_id)
    seed = PaymentAttempt.objects.filter(public_id=attempt_id, order__buyer_id=buyer_id).first()
    if seed is None:
        raise PaymentOrderError("Intento no disponible.")
    order = PaymentOrder.objects.select_for_update().get(pk=seed.order_id, buyer_id=buyer_id)
    attempt = PaymentAttempt.objects.select_for_update().get(pk=seed.pk, order=order)
    now = timezone.now()
    if (order.kind != "SUBSCRIPTION" or order.status != "REVIEW_REQUIRED"
        or order.currency != "CLP" or attempt.provider != "PAYPAL"
        or attempt.environment != "LIVE" or attempt.currency != "USD"
        or attempt.status != "CAPTURED" or attempt.amount_minor <= 0
        or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", attempt.provider_reference or "")
        or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", attempt.capture_reference or "")
        or not re.fullmatch(r"[0-9a-f]{64}", attempt.merchant_fingerprint or "")
        or attempt.capture_verified_at is None
        or not order.created_at <= attempt.capture_verified_at <= now):
        raise PaymentOrderError("Captura comercial no disponible.")
    rate = attempt.exchange_rate_clp_per_usd
    if rate is None or not rate.is_finite() or not Decimal("1") <= rate <= Decimal("100000"):
        raise PaymentOrderError("Evidencia de conversion no disponible.")
    expected = int((Decimal(order.amount_clp) * 100 / rate).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    if expected != attempt.amount_minor:
        raise PaymentOrderError("Importe capturado no coincide con la orden.")
    try:
        require_no_unresolved_webpay(buyer_id)
    except CheckoutConflict as exc:
        raise PaymentOrderError("Pago Webpay requiere revision.") from exc
    if has_active_subscription(buyer_id, order.subscription_id, now):
        raise PaymentOrderError("Existe otra membresia vigente.")
    terms = subscription_contract_terms(order, now)
    return {"order_id": str(order.public_id), "attempt_id": str(attempt.public_id),
            "subscription_id": order.subscription_id, "amount_clp": order.amount_clp,
            "amount_minor": attempt.amount_minor, "currency": "USD", "environment": "LIVE",
            "status": "REVIEW_REQUIRED", "fulfilled": False,
            "commercial_entitlements_granted": False, **terms}
