"""API privada de pagos de suscripciones DDPB-62."""

from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET
from django.views.decorators.vary import vary_on_headers

from .models import Suscripcion, Usuario
from .subscription_membership import has_active_subscription
from .subscription_quotes import QuoteError, create_quote


MAX_SUBSCRIPTION_ID = 2147483647


def _error(code, message, status=400):

    return JsonResponse(
        {
            "code": code,
            "detail": message,
        },
        status=status,
    )


def _artist(user_id):

    return Usuario.objects.filter(
        user_id=user_id,
        user__is_active=True,
        tipo_usu=Usuario.ARTISTA,
        cuenta_cerrada_en__isnull=True,
    ).first()


def _subscription_id(request):

    if set(request.GET) != {"subscription_id"}:
        return None

    values = request.GET.getlist("subscription_id")

    if len(values) != 1:
        return None

    value = values[0]

    if (
        not value
        or len(value) > 10
        or not value.isascii()
        or not value.isdigit()
    ):
        return None

    identifier = int(value)

    if not 1 <= identifier <= MAX_SUBSCRIPTION_ID:
        return None

    return identifier


@never_cache
@vary_on_headers("Cookie", "X-Subscription-Owner")
@require_GET
def subscription_quote_api(request):

    if not request.user.is_authenticated:

        return _error(
            "authentication_required",
            "Autenticacion requerida.",
            401,
        )

    buyer_id = request.user.pk

    expected_owner = request.headers.get(
        "X-Subscription-Owner"
    )

    if (
        expected_owner is not None
        and expected_owner != str(buyer_id)
    ):

        return _error(
            "identity_changed",
            "La identidad de la sesion ha cambiado.",
            409,
        )

    if not request.user.is_active or _artist(buyer_id) is None:

        return _error(
            "artist_required",
            "Solo los artistas habilitados pueden contratar.",
            403,
        )

    subscription_id = _subscription_id(request)

    if subscription_id is None:

        return _error(
            "invalid_subscription",
            "Identificador de suscripcion invalido.",
        )

    plan = (
        Suscripcion.objects
        .select_related("user__user")
        .filter(
            pk=subscription_id,
            activo=True,
            user__tipo_usu=Usuario.PRODUCTOR,
            user__user__is_active=True,
            user__cuenta_cerrada_en__isnull=True,
        )
        .exclude(user__user_id=buyer_id)
        .first()
    )

    if plan is None:

        return _error(
            "plan_unavailable",
            "La membresia no esta disponible.",
            404,
        )

    try:

        active = has_active_subscription(
            buyer_id,
            plan.pk,
        )

    except (ValueError, TypeError, OverflowError):

        return _error(
            "membership_review",
            "La contratacion existente requiere revision.",
            409,
        )

    if active:

        return _error(
            "membership_active",
            "Ya tienes una membresia vigente para este plan.",
            409,
        )

    try:

        quote = create_quote(
            buyer_id,
            plan,
        )

    except QuoteError as error:

        return _error(
            error.code,
            str(error),
            409,
        )

    return JsonResponse({
        **quote,
        "owner_id": str(buyer_id),
    })
