"""Persist explicitly accepted fine quote terms. No provider request or payment."""
from decimal import Decimal
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import transaction
from .models import Usuario, PayPalSubscriptionFineReservation, PayPalSubscriptionFinePaymentIntent
from .paypal_subscription_fine_quote import verify_paypal_subscription_fine_quote


@transaction.atomic
def persist_paypal_subscription_fine_quote(*, reservation_id, payer_id, quote_token):
    if (getattr(settings, "PAYPAL_SUBSCRIPTION_FINE_RESERVATION_ENABLED", False) is not True
            or getattr(settings, "PAYPAL_SUBSCRIPTION_FINE_QUOTE_ENABLED", False) is not True):
        raise ValidationError("Aceptacion de cotizacion PayPal deshabilitada.")
    if any(type(v) is not int or not 1 <= v <= 9223372036854775807
           for v in (reservation_id, payer_id)):
        raise ValidationError("Operacion no disponible.")
    account = get_user_model().objects.select_for_update().filter(pk=payer_id, is_active=True).first()
    if account is None:
        raise ValidationError("Operacion no disponible.")
    profile = Usuario.objects.select_for_update().filter(
        user_id=payer_id, tipo_usu=Usuario.PRODUCTOR, cuenta_cerrada_en__isnull=True).first()
    if profile is None:
        raise ValidationError("Operacion no disponible.")
    reservation = PayPalSubscriptionFineReservation.objects.select_for_update().filter(
        pk=reservation_id, payer_id=payer_id, obligation__report__producer_id=profile.pk).first()
    if reservation is None:
        raise ValidationError("Operacion no disponible.")
    terms = verify_paypal_subscription_fine_quote(reservation_id=reservation_id,
                                                payer_id=payer_id, quote_token=quote_token)
    values = {"amount_clp": terms["amount_clp"], "amount_minor": terms["amount_minor"],
              "currency": terms["currency"], "rate_clp_per_usd": Decimal(terms["rate_clp_per_usd"])}
    row = PayPalSubscriptionFinePaymentIntent.objects.filter(reservation=reservation).first()
    if row is not None:
        if any(getattr(row, k) != v for k, v in values.items()):
            raise ValidationError("Ya existen condiciones aceptadas diferentes. Requiere revision.")
        return row, False
    row = PayPalSubscriptionFinePaymentIntent(reservation=reservation, **values)
    row.full_clean()
    row.save(force_insert=True)
    return row, True
