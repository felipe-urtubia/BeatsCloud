"""Short-lived, signed fine quotes. No payment or provider side effects."""
import re
from decimal import Decimal, ROUND_HALF_UP, localcontext
from django.conf import settings
from django.core import signing
from django.core.exceptions import ValidationError
from .auth_backends import BeatsCloudModelBackend
from .models import Usuario, PayPalSubscriptionFineReservation

SALT = "beatscloud.paypal.subscription.fine.quote.v1"
MAX_AGE = 300


def _enabled():
    if getattr(settings, "PAYPAL_SUBSCRIPTION_FINE_QUOTE_ENABLED", False) is not True:
        raise ValidationError("Cotizacion de multas PayPal deshabilitada.")


def _rate(raw):
    if not isinstance(raw, str) or not re.fullmatch(r"[0-9]{1,6}(?:\.[0-9]{1,6})?", raw):
        raise ValidationError("Tasa CLP/USD no configurada o invalida.")
    value = Decimal(raw)
    if not Decimal(1) <= value <= Decimal(100000):
        raise ValidationError("Tasa CLP/USD fuera de rango.")
    return value


def _reservation(reservation_id, payer_id):
    if any(type(v) is not int or not 1 <= v <= 9223372036854775807
           for v in (reservation_id, payer_id)):
        raise ValidationError("Operacion no disponible.")
    profile = Usuario.objects.select_related("user").filter(
        user_id=payer_id, user__is_active=True, tipo_usu=Usuario.PRODUCTOR,
        cuenta_cerrada_en__isnull=True).first()
    if profile is None or not BeatsCloudModelBackend().user_can_authenticate(profile.user):
        raise ValidationError("Operacion no disponible.")
    row = PayPalSubscriptionFineReservation.objects.select_related("obligation__report").filter(
        pk=reservation_id, payer_id=payer_id, obligation__report__producer_id=profile.pk,
        obligation__report__status="RESOLVED").first()
    if row is None or row.amount_clp != row.obligation.fine_amount_clp:
        raise ValidationError("Operacion no disponible.")
    return row


def _terms(row, rate):
    with localcontext() as ctx:
        ctx.prec = 40
        amount_minor = int((Decimal(row.amount_clp) * 100 / rate).quantize(
            Decimal("1"), rounding=ROUND_HALF_UP))
    if not 1 <= amount_minor <= 999999999999:
        raise ValidationError("Importe USD no representable.")
    return {"version": 1, "kind": "SUBSCRIPTION_FINE", "provider": "PAYPAL",
            "reservation_id": row.pk, "obligation_id": row.obligation_id,
            "payer_id": row.payer_id, "request_id": str(row.request_id),
            "amount_clp": row.amount_clp, "currency": "USD", "amount_minor": amount_minor,
            "rate_clp_per_usd": format(rate, "f")}


def quote_paypal_subscription_fine(*, reservation_id, payer_id):
    _enabled()
    row = _reservation(reservation_id, payer_id)
    rate = _rate(getattr(settings, "PAYPAL_SUBSCRIPTION_FINE_CLP_PER_USD", ""))
    terms = _terms(row, rate)
    token = signing.dumps(terms, salt=SALT)
    return {**terms, "quote_token": token, "expires_in_seconds": MAX_AGE,
            "payment_created": False}


def verify_paypal_subscription_fine_quote(*, reservation_id, payer_id, quote_token):
    """Internal verification. Future checkout must persist these terms atomically."""
    _enabled()
    row = _reservation(reservation_id, payer_id)
    if not isinstance(quote_token, str) or not 1 <= len(quote_token) <= 4096:
        raise ValidationError("Cotizacion invalida.")
    try:
        terms = signing.loads(quote_token, salt=SALT, max_age=MAX_AGE)
        if not isinstance(terms, dict):
            raise ValueError("Invalid quote")
        expected = _terms(row, _rate(terms.get("rate_clp_per_usd")))
        if terms != expected or any(type(terms[k]) is not type(v) for k, v in expected.items()):
            raise ValueError("Quote mismatch")
    except (signing.BadSignature, ValueError, TypeError, KeyError, ValidationError):
        raise ValidationError("Cotizacion invalida, vencida o no disponible.") from None
    return expected
