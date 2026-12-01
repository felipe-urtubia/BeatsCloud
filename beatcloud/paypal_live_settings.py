"""Fail-closed commercial configuration, separate from Sandbox."""
from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit
import re

LIVE_FLAGS = ('PAYPAL_COMMERCIAL_FULFILLMENT_ENABLED', 'PAYPAL_SUBSCRIPTION_ACTIVATION_ENABLED', 'PAYPAL_SUBSCRIPTION_REFUND_RESERVATION_ENABLED', 'PAYPAL_SUBSCRIPTION_REFUND_PROCESSING_ENABLED', 'PAYPAL_LIVE_REFUND_ADAPTER_ENABLED', 'PAYPAL_SUBSCRIPTION_FINE_RESERVATION_ENABLED', 'PAYPAL_SUBSCRIPTION_FINE_QUOTE_ENABLED', 'PAYPAL_SUBSCRIPTION_FINE_ORDER_ENABLED', 'PAYPAL_SUBSCRIPTION_FINE_CAPTURE_ENABLED', 'PAYPAL_LIVE_FINE_ADAPTER_ENABLED', 'PAYPAL_LIVE_CHECKOUT_ADAPTER_ENABLED')
LIVE_FIELDS = ('PAYPAL_LIVE_CLIENT_ID', 'PAYPAL_LIVE_CLIENT_SECRET', 'PAYPAL_LIVE_MERCHANT_ID', 'PAYPAL_LIVE_CLP_PER_USD', 'PAYPAL_LIVE_RETURN_URL', 'PAYPAL_LIVE_CANCEL_URL')


def _credential(value):
    return isinstance(value, str) and 1 <= len(value) <= 2048 and all(33 <= ord(c) <= 126 for c in value)


def _rate(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{1,6}(?:\.[0-9]{1,6})?", value):
        return False
    try:
        number = Decimal(value)
        return number.is_finite() and Decimal("1") <= number <= Decimal("100000")
    except InvalidOperation:
        return False


def _callback(value):
    if not _credential(value):
        return False
    try:
        u = urlsplit(value)
        return (u.scheme == "https" and bool(u.hostname) and "." in u.hostname
                and u.username is None and u.password is None and u.port in (None, 443)
                and not u.fragment and not u.query and "\\" not in value)
    except ValueError:
        return False


def load_live_settings(environ, *, sandbox_enabled):
    result = {key: environ.get(key, "") for key in LIVE_FIELDS}
    client, secret, merchant, rate, returned, cancelled = (result[k] for k in LIVE_FIELDS)
    ready = bool(_credential(client) and _credential(secret)
                 and isinstance(merchant, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,64}", merchant)
                 and _rate(rate) and _callback(returned) and _callback(cancelled)
                 and returned != cancelled and client != environ.get("PAYPAL_SANDBOX_CLIENT_ID", "")
                 and secret != environ.get("PAYPAL_SANDBOX_CLIENT_SECRET", ""))
    active = bool(ready and sandbox_enabled is False and environ.get("PAYPAL_LIVE_ENABLED") == "true")
    result["PAYPAL_LIVE_CONFIG_READY"] = ready
    result["PAYPAL_LIVE_ENABLED"] = active
    result.update({key: active and environ.get(key) == "true" for key in LIVE_FLAGS})
    fine_rate = environ.get("PAYPAL_SUBSCRIPTION_FINE_CLP_PER_USD", "")
    result["PAYPAL_SUBSCRIPTION_FINE_CLP_PER_USD"] = fine_rate if _rate(fine_rate) else ""
    # Fine quote and downstream stages require a valid separate rate.
    if not _rate(fine_rate):
        for key in ("PAYPAL_SUBSCRIPTION_FINE_QUOTE_ENABLED", "PAYPAL_SUBSCRIPTION_FINE_ORDER_ENABLED",
                    "PAYPAL_SUBSCRIPTION_FINE_CAPTURE_ENABLED", "PAYPAL_LIVE_FINE_ADAPTER_ENABLED"):
            result[key] = False
    return result
