"""Commercial delivery after verified LIVE capture. Internal, no public routes."""
from django.db import IntegrityError
from .payment_orders import PaymentOrderError
from .paypal_client import PayPalError
from .paypal_live_checkout import _outside, _read, confirm_live_checkout, recover_live_checkout
from .paypal_live_checkout_client import PayPalLiveCheckoutClient, require
from .paypal_cart_fulfillment import fulfill_paypal_cart
from .paypal_subscription_activation import activate_paypal_subscription


def deliver_live_checkout(*, buyer_id, attempt_id):
    """Do not capture or create orders here. A failed delivery can be retried."""
    _outside()
    attempt = _read(buyer_id, attempt_id)
    require(attempt.status == 'CAPTURED')
    order = attempt.order
    if order.status != 'FULFILLED':
        require(order.status == 'REVIEW_REQUIRED')
        # Never trust a local CAPTURED row alone for first commercial delivery.
        with PayPalLiveCheckoutClient(attempt=attempt) as transport:
            capture_id = transport.confirmed_capture(transport.get_order())
        require(capture_id == attempt.capture_reference)
    else:
        require(order.commercial_fulfilled_attempt_id == attempt.pk)
    # Both existing fulfillment services re-lock buyer, order and capture,
    # revalidate terms and commit delivery atomically; replay is idempotent.
    try:
        if order.kind == 'CART':
            return fulfill_paypal_cart(buyer_id=buyer_id, attempt_id=attempt_id)
        require(order.kind == 'SUBSCRIPTION')
        return activate_paypal_subscription(buyer_id=buyer_id, attempt_id=attempt_id)
    except (PaymentOrderError, IntegrityError):
        raise PayPalError('Captura conservada; entrega comercial requiere revision.') from None


def confirm_and_deliver_live_checkout(*, buyer_id, attempt_id):
    confirm_live_checkout(buyer_id=buyer_id, attempt_id=attempt_id)
    return deliver_live_checkout(buyer_id=buyer_id, attempt_id=attempt_id)


def recover_and_deliver_live_checkout(*, buyer_id, attempt_id):
    recover_live_checkout(buyer_id=buyer_id, attempt_id=attempt_id)
    return deliver_live_checkout(buyer_id=buyer_id, attempt_id=attempt_id)
