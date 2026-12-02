from calendar import monthrange
from datetime import timedelta

from django.utils import timezone
from django.db.models import F

from .models import WebpayTransaction, SubscriptionBreachResolution, PaymentOrder, PayPalSubscriptionRefundExecution
from .subscription_plans import validate_plan_duration


MEMBERSHIP_DURATION = timedelta(days=30)


def calculate_subscription_expiry(starts_at, cantidad, unidad):
    if unidad == "dias" and cantidad == 30:
        return starts_at + MEMBERSHIP_DURATION

    validate_plan_duration(cantidad, unidad)

    meses = cantidad if unidad == "meses" else cantidad * 12

    total = starts_at.year * 12 + starts_at.month - 1 + meses
    year, month_index = divmod(total, 12)
    month = month_index + 1

    day = min(starts_at.day, monthrange(year, month)[1])

    return starts_at.replace(year=year, month=month, day=day)


def payment_expiry(payment):
    return calculate_subscription_expiry(
        payment.fulfilled_at,
        payment.suscripcion_duracion_cantidad,
        payment.suscripcion_duracion_unidad,
    )


def valid_subscription_payments(user_id, now=None):
    now = now or timezone.now()

    return WebpayTransaction.objects.filter(
        user_id=user_id,
        suscripcion__isnull=False,
        status=WebpayTransaction.ESTADO_AUTORIZADO,
        fulfilled_at__isnull=False,
        fulfilled_at__lte=now,
        archived_for_review=False,
    )


def is_subscription_refunded(payment, now=None):
    """Use confirmed refund evidence, not the historical payment status."""
    now = now if now is not None else timezone.now()
    return SubscriptionBreachResolution.objects.filter(
        payment_id=payment.pk,
        refund_status=SubscriptionBreachResolution.RefundStatus.CONFIRMED,
        refund_confirmed_at__lte=now,
    ).exists()


def subscription_periods(user_id, now=None):
    now = now or timezone.now()
    periods = {}

    payments = valid_subscription_payments(
        user_id, now
    ).order_by(
        "suscripcion_id",
        "-fulfilled_at",
        "-pk",
    )

    for payment in payments:
        plan_id = payment.suscripcion_id

        if plan_id in periods:
            continue

        expires_at = payment_expiry(payment)

        refunded = is_subscription_refunded(payment, now)
        periods[plan_id] = {
            "starts_at": payment.fulfilled_at,
            "expires_at": expires_at,
            "active": now < expires_at and not refunded,
            "revoked": refunded,
            "duration_count": payment.suscripcion_duracion_cantidad,
            "duration_unit": payment.suscripcion_duracion_unidad,
            "contract": payment.suscripcion_snapshot or None,
            "amount_clp": str(payment.amount),
        }

    for plan_id, period in _paypal_subscription_periods(user_id, now).items():
        if plan_id not in periods or period["starts_at"] > periods[plan_id]["starts_at"]:
            periods[plan_id] = period
    from .paypal_academic_delivery import academic_periods, merge_periods
    return merge_periods(periods, academic_periods(user_id, now))


def active_subscription_ids(user_id, now=None):
    return sorted(
        plan_id
        for plan_id, period in subscription_periods(
            user_id, now
        ).items()
        if period["active"]
    )


def has_active_subscription(user_id, plan_id, now=None):
    now = now or timezone.now()

    payment = (
        valid_subscription_payments(user_id, now)
        .filter(suscripcion_id=plan_id)
        .order_by("-fulfilled_at", "-pk")
        .first()
    )

    alternate = _paypal_subscription_periods(user_id, now, plan_id).get(plan_id)
    from .paypal_academic_delivery import academic_periods
    academic = academic_periods(user_id, now, plan_id).get(plan_id)
    if academic is not None and (alternate is None or academic["starts_at"] > alternate["starts_at"]):
        alternate = academic
    if alternate is not None and (payment is None or alternate["starts_at"] > payment.fulfilled_at):
        return alternate["active"]
    return (payment is not None and now < payment_expiry(payment)
            and not is_subscription_refunded(payment, now))


def _paypal_subscription_periods(user_id, now, plan_id=None):
    orders = PaymentOrder.objects.filter(
        buyer_id=user_id, kind="SUBSCRIPTION", status="FULFILLED",
        subscription__isnull=False, commercial_fulfilled_at__lte=now,
        commercial_fulfilled_attempt__provider="PAYPAL",
        commercial_fulfilled_attempt__environment="LIVE",
        commercial_fulfilled_attempt__status="CAPTURED",
        prepared_subscription_contract__attempt_id=F("commercial_fulfilled_attempt_id"),
        prepared_subscription_contract__prepared_at__lte=F("commercial_fulfilled_at"),
    )
    if plan_id is not None:
        orders = orders.filter(subscription_id=plan_id)
    periods = {}
    for order in orders.order_by("subscription_id", "-commercial_fulfilled_at", "-pk"):
        if order.subscription_id in periods:
            continue
        snapshot = order.subscription_snapshot
        start = order.commercial_fulfilled_at
        expiry = calculate_subscription_expiry(start, snapshot["duracion_cantidad"], snapshot["duracion_unidad"])
        refunded = paypal_refund_confirmed_at(order, now) is not None
        periods[order.subscription_id] = {
            "starts_at": start, "expires_at": expiry, "active": now < expiry and not refunded,
            "revoked": refunded,
            "duration_count": snapshot["duracion_cantidad"],
            "duration_unit": snapshot["duracion_unidad"],
            "contract": snapshot, "amount_clp": str(order.amount_clp),
        }
    return periods


def paypal_refund_confirmed_at(order, now=None):
    """Read persisted full-refund evidence for this exact subscription order."""
    now = now if now is not None else timezone.now()
    if (order.kind != "SUBSCRIPTION" or order.status != "FULFILLED"
            or order.commercial_fulfilled_attempt_id is None
            or order.commercial_fulfilled_at is None):
        return None
    return PayPalSubscriptionRefundExecution.objects.filter(
        reservation__obligation__order_id=order.pk,
        reservation__capture_id=order.commercial_fulfilled_attempt_id,
        reservation__capture__order_id=order.pk,
        reservation__capture__provider="PAYPAL",
        reservation__capture__environment="LIVE",
        reservation__capture__currency="USD",
        reservation__capture__status="CAPTURED",
        reservation__amount_minor=F("reservation__capture__amount_minor"),
        reservation__obligation__refund_amount_minor=F("reservation__amount_minor"),
        reservation__obligation__refund_amount_clp=order.amount_clp,
        status="CONFIRMED", refund_reference__isnull=False,
        confirmed_at__gte=order.commercial_fulfilled_at,
        confirmed_at__lte=now,
    ).exclude(refund_reference="").values_list("confirmed_at", flat=True).first()
