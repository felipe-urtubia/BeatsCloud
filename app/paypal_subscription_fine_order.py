"""Internal fine order creation orchestration. No HTTP adapter or capture operation."""
import re
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import connection, transaction, IntegrityError
from .models import (Usuario, PayPalSubscriptionFinePaymentIntent, PayPalSubscriptionFineOrder)

FLAGS = ("PAYPAL_SUBSCRIPTION_FINE_RESERVATION_ENABLED", "PAYPAL_SUBSCRIPTION_FINE_QUOTE_ENABLED",
         "PAYPAL_SUBSCRIPTION_FINE_ORDER_ENABLED")


def _enabled():
    if any(getattr(settings, flag, False) is not True for flag in FLAGS):
        raise ValidationError("Creacion de multa PayPal deshabilitada.")
    if connection.in_atomic_block or not connection.get_autocommit():
        raise ValidationError("Se requiere una transaccion independiente.")


@transaction.atomic(durable=True)
def _claim(intent_id, payer_id):
    if any(type(v) is not int or not 1 <= v <= 9223372036854775807 for v in (intent_id, payer_id)):
        raise ValidationError("Operacion no disponible.")
    account = get_user_model().objects.select_for_update().filter(pk=payer_id, is_active=True).first()
    profile = Usuario.objects.select_for_update().filter(user_id=payer_id, tipo_usu=Usuario.PRODUCTOR,
                                                       cuenta_cerrada_en__isnull=True).first()
    if account is None or profile is None:
        raise ValidationError("Operacion no disponible.")
    intent = PayPalSubscriptionFinePaymentIntent.objects.select_for_update(of=("self",)).filter(
        pk=intent_id, reservation__payer_id=payer_id,
        reservation__obligation__report__producer_id=profile.pk).first()
    if intent is None:
        raise ValidationError("Operacion no disponible.")
    reservation = intent.reservation
    obligation = reservation.obligation
    original = obligation.order
    capture = original.commercial_fulfilled_attempt
    if (original.status != "FULFILLED" or original.kind != "SUBSCRIPTION" or capture is None
            or capture.provider != "PAYPAL" or capture.environment != "LIVE" or capture.status != "CAPTURED"
            or capture.order_id != original.pk or obligation.report.status != "RESOLVED"
            or intent.amount_clp != reservation.amount_clp or intent.amount_clp != obligation.fine_amount_clp
            or intent.currency != "USD" or not re.fullmatch(r"[0-9a-f]{64}", capture.merchant_fingerprint or "")):
        raise ValidationError("Contrato original inconsistente.")
    existing = PayPalSubscriptionFineOrder.objects.filter(intent=intent).first()
    if existing is not None:
        return existing, None
    row = PayPalSubscriptionFineOrder.objects.create(intent=intent)
    # Unique purpose prefix; reservation UUID is not reused as a purchase identifier.
    terms = dict(request_id="fine-" + reservation.request_id.hex,
                 custom_id="fine-" + reservation.request_id.hex,
                 amount_minor=intent.amount_minor, currency="USD",
                 merchant_fingerprint=capture.merchant_fingerprint, environment="LIVE")
    return row, terms


def _valid(response, terms):
    return (isinstance(response, dict) and response.get("status") == "CREATED"
            and type(response.get("amount_minor")) is int
            and all(response.get(k) == v for k, v in terms.items())
            and isinstance(response.get("provider_reference"), str)
            and bool(re.fullmatch(r"[A-Za-z0-9_-]{1,64}", response["provider_reference"])))


@transaction.atomic(durable=True)
def _finish(row_id, reference):
    row = PayPalSubscriptionFineOrder.objects.select_for_update().get(pk=row_id)
    if row.status != "STARTING":
        return row
    row.status = "PENDING" if reference else "REVIEW_REQUIRED"
    row.provider_reference = reference
    row.save(update_fields=["status", "provider_reference", "updated_at"])
    return row


def create_paypal_subscription_fine_order(*, intent_id, payer_id, gateway):
    """Trusted server gateway only. One creation attempt, no retries or capture."""
    _enabled()
    row, terms = _claim(intent_id, payer_id)
    if terms is None:
        return row
    reference = None
    try:
        _enabled()
        response = gateway.create(**terms)
        if _valid(response, terms):
            reference = response["provider_reference"]
    except Exception:
        pass
    try:
        return _finish(row.pk, reference)
    except IntegrityError:
        # A duplicate provider identity is uncertain, never submit again.
        return _finish(row.pk, None)
