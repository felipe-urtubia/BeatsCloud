"""Local fine reservation. No gateway, charge, refund, or entitlement mutation."""
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import transaction
from .models import Usuario, PayPalSubscriptionBreachObligation, PayPalSubscriptionFineReservation
from .auth_backends import BeatsCloudModelBackend


@transaction.atomic
def reserve_paypal_subscription_fine(*, obligation_id, payer_id, expected_amount_clp):
    if getattr(settings, "PAYPAL_SUBSCRIPTION_FINE_RESERVATION_ENABLED", False) is not True:
        raise ValidationError("Reserva de multas PayPal deshabilitada.")
    if (any(type(v) is not int or not 1 <= v <= 9223372036854775807 for v in (obligation_id, payer_id))
            or type(expected_amount_clp) is not int or not 1 <= expected_amount_clp <= 99999999):
        raise ValidationError("Operacion no disponible.")
    account = get_user_model().objects.select_for_update().filter(pk=payer_id, is_active=True).first()
    if account is None or not BeatsCloudModelBackend().user_can_authenticate(account):
        raise ValidationError("Operacion no disponible.")
    producer = Usuario.objects.select_for_update().filter(user_id=payer_id, tipo_usu=Usuario.PRODUCTOR,
                                                          cuenta_cerrada_en__isnull=True).first()
    if producer is None:
        raise ValidationError("Operacion no disponible.")
    obligation = PayPalSubscriptionBreachObligation.objects.select_for_update().filter(
        pk=obligation_id, report__producer_id=producer.pk).first()
    if obligation is None or obligation.report.status != "RESOLVED" or obligation.fine_amount_clp != expected_amount_clp:
        raise ValidationError("Operacion no disponible.")
    row = PayPalSubscriptionFineReservation.objects.filter(obligation=obligation).first()
    if row is not None:
        if row.payer_id != payer_id or row.amount_clp != expected_amount_clp:
            raise ValidationError("Reserva existente requiere revision.")
        return row, False
    row = PayPalSubscriptionFineReservation(obligation=obligation, payer_id=payer_id, amount_clp=expected_amount_clp)
    row.full_clean()
    row.save(force_insert=True)
    return row, True
