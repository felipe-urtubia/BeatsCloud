"""Internal reservations for alternate checkout; never calls a provider."""
from uuid import UUID

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from .models import (
    HistorialCompra, HistorialVenta, PaymentOrder, Suscripcion, Track, Usuario, Venta,
)
from .payment_checkout_conflicts import (
    CheckoutConflict, require_no_open_payment_order, require_no_unresolved_webpay,
)
from .r2_account_guard import lock_r2_upload_owner
from .subscription_membership import has_active_subscription
from .subscription_quotes import verify_quote, validate_policy_consent


class PaymentOrderError(ValueError):
    pass


def _lock_artist(buyer_id):
    if type(buyer_id) is not int or buyer_id <= 0 or not lock_r2_upload_owner(buyer_id):
        raise PaymentOrderError("Cuenta no habilitada.")
    # Same buyer lock and order of acquisition as Webpay checkout.
    get_user_model().objects.select_for_update().get(pk=buyer_id)
    artist = Usuario.objects.filter(user_id=buyer_id, tipo_usu=Usuario.ARTISTA,
                                    cuenta_cerrada_en__isnull=True).first()
    if artist is None:
        raise PaymentOrderError("Solo artistas habilitados pueden comprar.")
    return artist


def _check_conflicts(buyer_id):
    try:
        require_no_open_payment_order(buyer_id)
        require_no_unresolved_webpay(buyer_id)
    except CheckoutConflict as exc:
        raise PaymentOrderError(str(exc)) from exc


def _save_order(**data):
    order = PaymentOrder(**data)
    try:
        order.full_clean()
    except ValidationError as exc:
        raise PaymentOrderError("Datos de orden invalidos.") from exc
    order.save(force_insert=True)
    return order


def _expected_amount(value):
    if type(value) is not int or not 1 <= value <= 99999999:
        raise PaymentOrderError("Importe CLP esperado invalido.")


@transaction.atomic
def reserve_cart_order(*, buyer_id, expected_amount_clp):
    _expected_amount(expected_amount_clp)
    artist = _lock_artist(buyer_id)
    _check_conflicts(buyer_id)
    cart = Venta.objects.filter(usuario_id=artist, completada=False)
    initial = list(cart.order_by("pk").values_list("pk", "track_id"))
    if not initial:
        raise PaymentOrderError("Carrito vacio.")
    track_ids = {track_id for _, track_id in initial}
    tracks = {track.pk: track for track in Track.objects.select_for_update().filter(
        pk__in=track_ids).order_by("pk")}
    rows = list(cart.select_for_update().order_by("pk"))
    if [(row.pk, row.track_id) for row in rows] != initial:
        raise PaymentOrderError("El carrito cambio. Actualiza antes de pagar.")
    if len(tracks) != len(track_ids) or len(track_ids) != len(rows):
        raise PaymentOrderError("Carrito invalido o duplicado.")
    from .paypal_academic_evidence import academic_track_ids
    if (track_ids & academic_track_ids(artist.user)
            or HistorialCompra.objects.filter(usuario=artist, track_id__in=track_ids).exists()
            or HistorialVenta.objects.filter(comprador_id=buyer_id, track_id__in=track_ids).exists()):
        raise PaymentOrderError("El carrito contiene pistas ya adquiridas.")
    snapshot = []
    for row in rows:
        track = tracks[row.track_id]
        producer = track.usuario
        if (track.is_retired or track.media_status != "ready"
                or producer.tipo_usu != Usuario.PRODUCTOR or producer.user_id == buyer_id
                or not producer.user.is_active or producer.cuenta_cerrada_en is not None):
            raise PaymentOrderError("El carrito contiene pistas no disponibles.")
        # Preserve current cart pricing and the existing 19% IVA calculation.
        if (type(track.precio) is not int or track.precio < 0
                or row.precio != track.precio or row.iva != int(round(track.precio * 0.19))
                or row.precio_total != row.precio + row.iva):
            raise PaymentOrderError("El precio del carrito cambio o no es valido.")
        snapshot.append(dict(venta_id=row.pk, track_id=row.track_id,
                             precio=row.precio, iva=row.iva))
    total = sum(item["precio"] + item["iva"] for item in snapshot)
    if total != expected_amount_clp:
        raise PaymentOrderError("El total cambio. Confirma el nuevo importe.")
    return _save_order(buyer_id=buyer_id, kind="CART", amount_clp=total,
                       cart_snapshot=snapshot)


@transaction.atomic
def reserve_subscription_order(*, buyer_id, subscription_id, quote_token,
                               policy_acceptance_digest=None):
    artist = _lock_artist(buyer_id)
    _check_conflicts(buyer_id)
    if type(subscription_id) is not int or subscription_id <= 0:
        raise PaymentOrderError("Plan invalido.")
    plan = Suscripcion.objects.select_for_update().filter(pk=subscription_id, activo=True).first()
    if plan is None:
        raise PaymentOrderError("Plan no disponible.")
    producer = plan.user
    if (producer.tipo_usu != Usuario.PRODUCTOR or producer.user_id == buyer_id
            or not producer.user.is_active or producer.cuenta_cerrada_en is not None):
        raise PaymentOrderError("Productor no disponible.")
    terms = verify_quote(quote_token, buyer_id, plan)
    validate_policy_consent(terms, policy_acceptance_digest)
    if has_active_subscription(buyer_id, plan.pk):
        raise PaymentOrderError("Ya existe una membresia activa.")
    snapshot = dict(detalle=terms["title"], descripcion=terms["description"],
                    beneficios=terms["benefits"], precio=terms["amount_clp"],
                    duracion_cantidad=terms["duration_count"], duracion_unidad=terms["duration_unit"])
    if "penalty_policy" in terms:
        policy = terms["penalty_policy"]
        snapshot.update(penalty_policy=policy, artist_policy_acceptance={
            "buyer_id": buyer_id, "digest": policy["digest"], "version": policy["version"],
            "accepted_at": timezone.now().isoformat(),
        })
    return _save_order(buyer_id=buyer_id, kind="SUBSCRIPTION", amount_clp=terms["amount_clp"],
                       subscription=plan, subscription_snapshot=snapshot)


@transaction.atomic
def cancel_unstarted_order(*, buyer_id, public_id):
    _lock_artist(buyer_id)
    if not isinstance(public_id, UUID):
        raise PaymentOrderError("Orden no disponible.")
    order = PaymentOrder.objects.select_for_update().filter(buyer_id=buyer_id, public_id=public_id).first()
    if order is None:
        raise PaymentOrderError("Orden no disponible.")
    if order.status == PaymentOrder.Status.CANCELLED and not order.attempts.exists():
        return order
    if order.status != PaymentOrder.Status.OPEN or order.attempts.exists():
        raise PaymentOrderError("La orden requiere conciliacion antes de cancelar.")
    order.status = PaymentOrder.Status.CANCELLED
    order.save(update_fields=["status", "updated_at"])
    return order
