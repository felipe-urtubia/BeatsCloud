"""Validacion estricta de solicitudes comerciales DDPB-62."""

import json
import re
from dataclasses import dataclass

from django.core.exceptions import RequestDataTooBig
from django.http.request import RawPostDataException

from .subscription_quotes import QUOTE_MAX_LENGTH


MAX_BODY_BYTES = 131072
MAX_JSON_DEPTH = 32
MAX_SUBSCRIPTION_ID = 2147483647

TOKEN_PATTERN = re.compile(
    r"[A-Za-z0-9_.:-]+"
)


class PaymentRequestError(ValueError):

    def __init__(self, code, message, status=400):

        self.code = code
        self.status = status

        super().__init__(message)


@dataclass(frozen=True, slots=True)
class PaymentRequest:

    subscription_id: int | None = None
    quote_token: str | None = None
    policy_acceptance_digest: str | None = None

    @property
    def is_subscription(self):

        return self.subscription_id is not None


def _reject_constant(value):

    raise ValueError("Constante JSON invalida.")


def _unique_object(pairs):

    result = {}

    for key, value in pairs:

        if key in result:
            raise ValueError("Clave JSON duplicada.")

        result[key] = value

    return result


def _validate_json_depth(raw):
    """Limita la profundidad antes de deserializar JSON."""

    depth = 0
    in_string = False
    escaped = False

    for char in raw:

        if in_string:

            if escaped:
                escaped = False

            elif char == 92:
                # Barra invertida.
                escaped = True

            elif char == 34:
                # Comillas dobles.
                in_string = False

            continue

        if char == 34:

            in_string = True

        elif char in (123, 91):

            # Apertura de objeto o arreglo.
            depth += 1

            if depth > MAX_JSON_DEPTH:

                raise ValueError(
                    "Profundidad JSON excedida."
                )

        elif char in (125, 93):

            # Cierre de objeto o arreglo.
            depth -= 1

            if depth < 0:

                raise ValueError(
                    "Estructura JSON invalida."
                )


def parse_payment_request(request):
    """Distingue carrito y suscripcion sin conversiones ambiguas."""

    content_type = (
        request.content_type or ""
    ).lower()

    try:

        raw = request.body

    except RequestDataTooBig:

        raise PaymentRequestError(
            "body_too_large",
            "La solicitud excede el limite permitido.",
            413,
        ) from None

    except RawPostDataException:

        raise PaymentRequestError(
            "invalid_body",
            "No fue posible leer la solicitud.",
        ) from None

    if len(raw) > MAX_BODY_BYTES:

        raise PaymentRequestError(
            "body_too_large",
            "La solicitud excede el limite permitido.",
            413,
        )

    # React utiliza POST sin cuerpo para pagar el carrito.
    if not raw:

        if content_type not in ("", "application/json"):

            raise PaymentRequestError(
                "unsupported_media_type",
                "Se requiere contenido JSON.",
                415,
            )

        return PaymentRequest()

    if content_type != "application/json":

        raise PaymentRequestError(
            "unsupported_media_type",
            "Se requiere contenido JSON.",
            415,
        )

    try:

        _validate_json_depth(raw)

        data = json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=_unique_object,
            parse_constant=_reject_constant,
        )

    except (
        ValueError,
        TypeError,
        UnicodeError,
        RecursionError,
        OverflowError,
    ):

        raise PaymentRequestError(
            "invalid_json",
            "La solicitud contiene JSON invalido.",
        ) from None

    if type(data) is not dict:

        raise PaymentRequestError(
            "invalid_body",
            "La solicitud debe ser un objeto JSON.",
        )

    if not data:

        return PaymentRequest()

    allowed = {
        "subscription_id",
        "quote_token",
        "policy_acceptance_digest",
    }

    if set(data) - allowed:

        raise PaymentRequestError(
            "unexpected_fields",
            "La solicitud contiene campos no permitidos.",
        )

    subscription_id = data.get("subscription_id")

    if (
        type(subscription_id) is not int
        or not 1 <= subscription_id <= MAX_SUBSCRIPTION_ID
    ):

        raise PaymentRequestError(
            "invalid_subscription",
            "Identificador de suscripcion invalido.",
        )

    token = data.get("quote_token")

    if "quote_token" not in data:

        raise PaymentRequestError(
            "quote_required",
            "Debes confirmar una cotizacion antes de pagar.",
        )

    if (
        type(token) is not str
        or not token
        or len(token) > QUOTE_MAX_LENGTH
        or TOKEN_PATTERN.fullmatch(token) is None
    ):

        raise PaymentRequestError(
            "invalid_quote",
            "Formato de cotizacion invalido.",
        )

    digest = data.get("policy_acceptance_digest")
    if "policy_acceptance_digest" in data and (
        type(digest) is not str or re.fullmatch(r"[a-f0-9]{64}", digest) is None
    ):
        raise PaymentRequestError("invalid_policy_acceptance", "Confirmacion de politica invalida.")
    return PaymentRequest(
        subscription_id=subscription_id,
        quote_token=token,
        policy_acceptance_digest=digest,
    )
