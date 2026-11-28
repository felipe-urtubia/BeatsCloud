"""Entrega transaccional de membresias DDPB-62."""

from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

from .models import Usuario, WebpayTransaction
from .r2_account_guard import lock_r2_upload_owner
from .subscription_membership import has_active_subscription
from .webpay_reconciliation import _is_authorized, _matches_order


class SubscriptionDeliveryError(ValueError):
    pass


def fulfill_subscription(original, token, response):

    if (
        original is None
        or original.suscripcion_id is None
        or not token
        or token != original.webpay_token
        or not _is_authorized(response)
        or not _matches_order(original, response)
    ):
        raise SubscriptionDeliveryError("Pago no verificable.")

    with transaction.atomic():

        if not lock_r2_upload_owner(original.user_id):
            raise SubscriptionDeliveryError("Cuenta no habilitada.")

        get_user_model().objects.select_for_update().get(
            pk=original.user_id
        )

        order = (
            WebpayTransaction.objects.select_for_update()
            .filter(pk=original.pk)
            .first()
        )

        if order is None:
            raise SubscriptionDeliveryError("Orden no disponible.")

        if (
            order.archived_for_review
            or order.suscripcion_id is None
            or order.user_id != original.user_id
            or order.suscripcion_id != original.suscripcion_id
            or order.buy_order != original.buy_order
            or order.session_id != original.session_id
            or not order.session_id
            or order.amount != original.amount
            or order.webpay_token != token
            or order.suscripcion_snapshot != original.suscripcion_snapshot
            or order.suscripcion_duracion_cantidad
                != original.suscripcion_duracion_cantidad
            or order.suscripcion_duracion_unidad
                != original.suscripcion_duracion_unidad
            or not _matches_order(order, response)
            or order.status not in (
                WebpayTransaction.ESTADO_PENDIENTE,
                WebpayTransaction.ESTADO_AUTORIZADO,
            )
        ):
            raise SubscriptionDeliveryError("Orden requiere revision.")

        if order.fulfilled_at is not None:

            if order.status != WebpayTransaction.ESTADO_AUTORIZADO:
                raise SubscriptionDeliveryError("Estado inconsistente.")

            return order

        profile = (
            Usuario.objects.select_for_update()
            .filter(
                user_id=order.user_id,
                user__is_active=True,
                tipo_usu=Usuario.ARTISTA,
                cuenta_cerrada_en__isnull=True,
            )
            .first()
        )

        if profile is None:
            raise SubscriptionDeliveryError("Comprador no habilitado.")

        if has_active_subscription(
            order.user_id,
            order.suscripcion_id,
        ):
            raise SubscriptionDeliveryError(
                "Existe otra membresia vigente."
            )

        profile.sus.add(order.suscripcion_id)

        order.status = WebpayTransaction.ESTADO_AUTORIZADO
        order.fulfilled_at = timezone.now()

        order.save(update_fields=["status", "fulfilled_at"])

        return order
