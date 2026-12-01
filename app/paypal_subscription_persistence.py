"""Persist prepared subscription evidence without activating membership."""
from uuid import UUID
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from .models import PaymentAttempt, PaymentOrder, SubscriptionPaymentContract
from .payment_orders import PaymentOrderError, _lock_artist
from .paypal_subscription_contract import prepare_paypal_subscription


@transaction.atomic
def persist_paypal_subscription_contract(*, buyer_id, attempt_id):
    if getattr(settings, "PAYPAL_COMMERCIAL_FULFILLMENT_ENABLED", False) is not True:
        raise PaymentOrderError("Preparacion comercial deshabilitada.")
    if not isinstance(attempt_id, UUID):
        raise PaymentOrderError("Intento no disponible.")
    _lock_artist(buyer_id)
    seed = PaymentAttempt.objects.filter(public_id=attempt_id, order__buyer_id=buyer_id).first()
    if seed is None:
        raise PaymentOrderError("Intento no disponible.")
    order = PaymentOrder.objects.select_for_update().get(pk=seed.order_id, buyer_id=buyer_id)
    attempt = PaymentAttempt.objects.select_for_update().get(pk=seed.pk, order=order)
    # Reuse all contract, conversion, account and membership checks.
    prepare_paypal_subscription(buyer_id=buyer_id, attempt_id=attempt_id)
    record = SubscriptionPaymentContract.objects.filter(order=order).first()
    if record is None:
        record = SubscriptionPaymentContract.objects.create(
            order=order, attempt=attempt, prepared_at=timezone.now(),
        )
    elif record.attempt_id != attempt.pk:
        raise PaymentOrderError("Contrato preparado inconsistente.")
    return {
        "order_id": str(order.public_id),
        "attempt_id": str(attempt.public_id),
        "subscription_id": order.subscription_id,
        "prepared_at": record.prepared_at.isoformat(),
        "contract_prepared": True,
        "contract": order.subscription_snapshot,
        "status": order.status,
        "fulfilled": False,
        "commercial_entitlements_granted": False,
    }
