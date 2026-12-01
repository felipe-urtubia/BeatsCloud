"""Shared checkout exclusion. All callers must hold the buyer row lock."""
from django.db import transaction
from django.db.models import Q

from .models import PaymentOrder, WebpayTransaction


class CheckoutConflict(Exception):
    pass


def require_no_open_payment_order(buyer_id):
    if not transaction.get_connection().in_atomic_block:
        raise RuntimeError("Se requiere una transaccion activa.")
    if PaymentOrder.objects.filter(buyer_id=buyer_id, status__in=["OPEN", "REVIEW_REQUIRED"]).exists():
        raise CheckoutConflict("Ya existe una orden de otro medio de pago pendiente de resolucion.")


def require_no_unresolved_webpay(buyer_id):
    if not transaction.get_connection().in_atomic_block:
        raise RuntimeError("Se requiere una transaccion activa.")
    if WebpayTransaction.objects.filter(user_id=buyer_id, archived_for_review=False).filter(
        Q(status=WebpayTransaction.ESTADO_PENDIENTE)
        | Q(status=WebpayTransaction.ESTADO_AUTORIZADO, fulfilled_at__isnull=True)
    ).exists():
        raise CheckoutConflict("Existe una operacion Webpay pendiente de resolucion.")
