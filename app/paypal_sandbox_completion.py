"""Close verified Sandbox payments without commercial delivery."""

import re
from uuid import UUID

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .models import PaymentAttempt, PaymentOrder
from .payment_orders import PaymentOrderError, _lock_artist


def _valid_reference(value):
    return (
        isinstance(value, str)
        and re.fullmatch(r"[A-Za-z0-9_-]{1,64}", value)
        is not None
    )


@transaction.atomic
def complete_sandbox_order(*, buyer_id, attempt_id):

    academic = getattr(settings, "BEATSCLOUD_ACADEMIC_SANDBOX", False) is True
    if academic:
        from beatcloud.academic_sandbox_runtime import academic_runtime_ready
        allowed = academic_runtime_ready()
    else:
        allowed = settings.DEBUG is True and getattr(settings, "PAYPAL_SANDBOX_ENABLED", False) is True
    if not allowed:
        raise PaymentOrderError("Cierre Sandbox deshabilitado.")

    if not isinstance(attempt_id, UUID):
        raise PaymentOrderError("Intento no disponible.")

    _lock_artist(buyer_id)

    seed = PaymentAttempt.objects.filter(
        public_id=attempt_id,
        order__buyer_id=buyer_id,
    ).first()

    if seed is None:
        raise PaymentOrderError("Intento no disponible.")

    order = PaymentOrder.objects.select_for_update().get(
        pk=seed.order_id,
        buyer_id=buyer_id,
    )

    attempt = PaymentAttempt.objects.select_for_update().get(
        pk=seed.pk,
        order=order,
    )

    now = timezone.now()

    if (
        attempt.provider != "PAYPAL"
        or attempt.environment != "TEST"
        or attempt.currency != "USD"
        or attempt.status != "CAPTURED"
        or attempt.amount_minor <= 0
        or not _valid_reference(attempt.provider_reference)
        or not _valid_reference(attempt.capture_reference)
        or not attempt.capture_verified_at
        or not order.created_at <= attempt.capture_verified_at <= now
    ):
        raise PaymentOrderError(
            "Captura Sandbox no verificable."
        )

    if order.status == "TEST_COMPLETED":

        if (
            order.sandbox_completed_attempt_id != attempt.pk
            or order.sandbox_completed_at is None
            or order.sandbox_completed_at < attempt.capture_verified_at
            or order.sandbox_completed_at > now
        ):
            raise PaymentOrderError("Cierre Sandbox inconsistente.")

        if academic:
            from .paypal_academic_delivery import close_academic_cart
            close_academic_cart(order, buyer_id=buyer_id, now=now)
        return _result(order, attempt)

    if (
        order.status != "REVIEW_REQUIRED"
        or order.sandbox_completed_at is not None
        or order.sandbox_completed_attempt_id is not None
    ):
        raise PaymentOrderError(
            "Orden no disponible para cierre Sandbox."
        )

    order.status = "TEST_COMPLETED"
    order.sandbox_completed_at = now
    order.sandbox_completed_attempt = attempt

    order.full_clean()

    order.save(update_fields=[
        "status",
        "sandbox_completed_at",
        "sandbox_completed_attempt",
        "updated_at",
    ])

    if academic:
        from .paypal_academic_delivery import close_academic_cart
        close_academic_cart(order, buyer_id=buyer_id, now=now)
    return _result(order, attempt)


def _result(order, attempt):
    return {
        "order_id": str(order.public_id),
        "attempt_id": str(attempt.public_id),
        "status": "TEST_COMPLETED",
        "environment": "TEST",
        "amount_clp": order.amount_clp,
        "amount_minor": attempt.amount_minor,
        "currency": attempt.currency,
        "test_completed": True,
        "fulfilled": False,
        "commercial_entitlements_granted": False,
        "completed_at": order.sandbox_completed_at.isoformat(),
    }
