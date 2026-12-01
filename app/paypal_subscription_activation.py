"""Internal subscription activation; disabled until LIVE and refunds are ready."""
from uuid import UUID
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from .models import PaymentAttempt, PaymentOrder, SubscriptionPaymentContract
from .payment_orders import PaymentOrderError, _lock_artist
from .paypal_subscription_contract import subscription_contract_terms
from .paypal_subscription_persistence import persist_paypal_subscription_contract
from .subscription_membership import paypal_refund_confirmed_at


def _result(order, attempt):
    terms = subscription_contract_terms(order, order.commercial_fulfilled_at)
    refunded = paypal_refund_confirmed_at(order) is not None
    return {
        "order_id": str(order.public_id), "attempt_id": str(attempt.public_id),
        "subscription_id": order.subscription_id, "status": "FULFILLED",
        "fulfilled": True, "commercial_entitlements_granted": not refunded,
        "refund_confirmed": refunded,
        "starts_at": terms["prospective_starts_at"],
        "expires_at": terms["prospective_expires_at"], "contract": terms["contract"],
    }


@transaction.atomic
def activate_paypal_subscription(*, buyer_id, attempt_id):
    if (getattr(settings, "PAYPAL_COMMERCIAL_FULFILLMENT_ENABLED", False) is not True
        or getattr(settings, "PAYPAL_SUBSCRIPTION_ACTIVATION_ENABLED", False) is not True):
        raise PaymentOrderError("Activacion comercial deshabilitada.")
    if not isinstance(attempt_id, UUID):
        raise PaymentOrderError("Intento no disponible.")
    artist = _lock_artist(buyer_id)
    seed = PaymentAttempt.objects.filter(public_id=attempt_id, order__buyer_id=buyer_id).first()
    if seed is None:
        raise PaymentOrderError("Intento no disponible.")
    order = PaymentOrder.objects.select_for_update().get(pk=seed.order_id, buyer_id=buyer_id)
    attempt = PaymentAttempt.objects.select_for_update().get(pk=seed.pk, order=order)
    if order.kind != "SUBSCRIPTION":
        raise PaymentOrderError("Contrato no disponible.")
    if order.status == "FULFILLED":
        if (order.commercial_fulfilled_attempt_id != attempt.pk
            or order.commercial_fulfilled_at is None
            or not SubscriptionPaymentContract.objects.filter(order=order, attempt=attempt).exists()):
            raise PaymentOrderError("Activacion inconsistente.")
        return _result(order, attempt)
    # Recheck capture, conversion, original terms and active memberships under the buyer lock.
    persist_paypal_subscription_contract(buyer_id=buyer_id, attempt_id=attempt_id)
    starts_at = timezone.now()
    subscription_contract_terms(order, starts_at)
    artist.sus.add(order.subscription_id)
    order.status = "FULFILLED"
    order.commercial_fulfilled_attempt = attempt
    order.commercial_fulfilled_at = starts_at
    order.full_clean()
    order.save(update_fields=["status", "commercial_fulfilled_attempt", "commercial_fulfilled_at", "updated_at"])
    return _result(order, attempt)
