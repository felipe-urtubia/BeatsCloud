"""Cotizaciones comerciales firmadas para DDPB-62."""

import json

from django.core import signing

from .subscription_plans import validate_subscription_plan
from .subscription_penalty_policy import accepted_policy_for_contract


QUOTE_SALT = "beatscloud.subscription-payment.quote.v1"
QUOTE_MAX_AGE = 600
QUOTE_MAX_LENGTH = 65536
QUOTE_VERSION = 1


class QuoteError(ValueError):
    """Error comercial controlado de una cotizacion."""

    def __init__(self, code, message):
        self.code = code
        super().__init__(message)


def _positive_id(value):
    return type(value) is int and value > 0


def _canonical(value):
    return json.dumps(
        value,
        sort_keys=True,
        ensure_ascii=True,
        separators=(",", ":"),
        allow_nan=False,
    )


def build_quote_terms(buyer_id, plan):
    """Construye condiciones desde un plan obtenido del servidor."""

    if not _positive_id(buyer_id):
        raise QuoteError(
            "invalid_buyer",
            "Comprador no valido.",
        )

    if plan.activo is not True:
        raise QuoteError(
            "plan_unavailable",
            "La membresia no esta disponible.",
        )

    producer_id = plan.user_id
    producer_user_id = plan.user.user_id

    if not all(
        _positive_id(value)
        for value in (
            plan.pk,
            producer_id,
            producer_user_id,
        )
    ):
        raise QuoteError(
            "invalid_plan",
            "Identidad comercial no valida.",
        )

    if buyer_id == producer_user_id:
        raise QuoteError(
            "own_plan",
            "No puedes contratar tu propia membresia.",
        )

    plan_data = {
        "detalle": plan.detalle,
        "precio": plan.precio,
        "descripcion": plan.descripcion,
        "beneficios": plan.beneficios,
        "activo": plan.activo,
        "duracion_cantidad": plan.duracion_cantidad,
        "duracion_unidad": plan.duracion_unidad,
    }

    try:

        if type(plan.precio) is not int:
            raise ValueError("Precio no entero.")

        validate_subscription_plan(plan_data)

    except (TypeError, ValueError):

        raise QuoteError(
            "invalid_plan",
            "Las condiciones del plan no son validas.",
        ) from None

    try:
        policy = accepted_policy_for_contract(producer_id)
    except ValueError as error:
        raise QuoteError("penalty_policy_unavailable", str(error)) from None

    return {
        **({"penalty_policy": policy} if policy is not None else {}),
        "version": QUOTE_VERSION,
        "buyer_id": buyer_id,
        "subscription_id": plan.pk,
        "producer_id": producer_id,
        "producer_user_id": producer_user_id,
        "title": plan.detalle,
        "description": plan.descripcion,
        "benefits": list(plan.beneficios),
        "amount_clp": plan.precio,
        "currency": "CLP",
        "duration_count": plan.duracion_cantidad,
        "duration_unit": plan.duracion_unidad,
    }


def validate_policy_consent(terms, digest):
    """Require explicit acknowledgement of the signed policy, if present."""
    policy = terms.get("penalty_policy")
    if policy is None:
        if digest is not None:
            raise QuoteError("invalid_quote", "La cotizacion no contiene esa politica.")
        return
    if type(digest) is not str or digest != policy["digest"]:
        raise QuoteError("invalid_quote", "Debes confirmar la politica de responsabilidad vigente.")


def create_quote(buyer_id, plan):
    """Genera una cotizacion temporal firmada."""

    terms = build_quote_terms(buyer_id, plan)

    token = signing.dumps(
        terms,
        salt=QUOTE_SALT,
        compress=False,
    )

    if len(token) > QUOTE_MAX_LENGTH:
        raise QuoteError(
            "invalid_plan",
            "Las condiciones exceden el limite permitido.",
        )

    return {
        **terms,
        "quote_token": token,
        "expires_in": QUOTE_MAX_AGE,
    }


def verify_quote(token, buyer_id, plan):
    """Verifica firma, titularidad y condiciones actuales."""

    if (
        not isinstance(token, str)
        or not token
        or len(token) > QUOTE_MAX_LENGTH
    ):
        raise QuoteError(
            "invalid_quote",
            "Cotizacion no valida.",
        )

    try:

        signed = signing.loads(
            token,
            salt=QUOTE_SALT,
            max_age=QUOTE_MAX_AGE,
        )

    except signing.SignatureExpired:

        raise QuoteError(
            "expired_quote",
            "La cotizacion vencio. Solicita una nueva.",
        ) from None

    except (
        signing.BadSignature,
        ValueError,
        TypeError,
        UnicodeError,
    ):

        raise QuoteError(
            "invalid_quote",
            "Cotizacion no valida.",
        ) from None

    if not isinstance(signed, dict):
        raise QuoteError(
            "invalid_quote",
            "Cotizacion no valida.",
        )

    if (
        type(signed.get("buyer_id")) is not int
        or signed["buyer_id"] != buyer_id
        or not _positive_id(buyer_id)
    ):
        raise QuoteError(
            "invalid_quote",
            "Cotizacion no valida.",
        )

    if (
        type(signed.get("subscription_id")) is not int
        or signed["subscription_id"] != plan.pk
    ):
        raise QuoteError(
            "invalid_quote",
            "Cotizacion no valida.",
        )

    current = build_quote_terms(buyer_id, plan)

    try:

        matches = _canonical(signed) == _canonical(current)

    except (TypeError, ValueError, OverflowError):

        matches = False

    if not matches:
        raise QuoteError(
            "quote_changed",
            "Las condiciones cambiaron. Confirma nuevamente.",
        )

    return current
