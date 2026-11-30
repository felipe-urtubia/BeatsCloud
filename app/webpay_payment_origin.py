"""Server-owned identity of the configured Webpay merchant."""
from hashlib import sha256

from django.conf import settings
from transbank.common.integration_type import IntegrationType


def current_payment_origin():
    mode = settings.TRANSBANK_INTEGRATION_TYPE

    if mode == IntegrationType.TEST:
        environment = "TEST"
    elif mode == IntegrationType.LIVE:
        environment = "LIVE"
    else:
        raise ValueError("Entorno Webpay no reconocido.")

    code = getattr(settings, "TRANSBANK_COMMERCE_CODE", "")
    key = getattr(settings, "TRANSBANK_API_KEY", "")

    valid_code = (
        isinstance(code, str)
        and bool(code.strip())
        and code == code.strip()
    )

    valid_key = (
        isinstance(key, str)
        and bool(key.strip())
        and key == key.strip()
    )

    if not valid_code or not valid_key:
        if environment == "LIVE":
            raise ValueError("Configuracion comercial Webpay incompleta.")
        return "UNKNOWN", ""

    identity = f"beatscloud:webpay:v1:{environment}:{code}"
    fingerprint = sha256(identity.encode("utf-8")).hexdigest()

    return environment, fingerprint


def matches_payment_origin(payment):
    environment, fingerprint = current_payment_origin()

    return (
        environment in ("TEST", "LIVE")
        and bool(fingerprint)
        and payment.payment_environment == environment
        and payment.payment_merchant_fingerprint == fingerprint
    )


def allows_payment_operation(payment, *, allow_legacy_test=False):
    """Check origin before contacting the configured provider."""
    try:
        if matches_payment_origin(payment):
            return True
    except ValueError:
        return False

    # Compatibility only for historical TEST operations.
    # UNKNOWN must never authorize a LIVE operation.
    return (
        allow_legacy_test is True
        and settings.TRANSBANK_INTEGRATION_TYPE == IntegrationType.TEST
        and payment.payment_environment == "UNKNOWN"
        and payment.payment_merchant_fingerprint == ""
    )


def require_payment_operation(payment, *, allow_legacy_test=False):
    if not allows_payment_operation(
        payment,
        allow_legacy_test=allow_legacy_test,
    ):
        raise ValueError(
            "El origen del pago no coincide con el comercio configurado."
        )
