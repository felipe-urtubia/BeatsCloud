"""Gated Payments v2 adapter. No public route or live caller is installed."""
import hashlib
import re
from uuid import UUID
from urllib.parse import urlsplit
import requests
from django.conf import settings
from django.db import connection
from .paypal_client import usd_value

BASE = "https://api-m.paypal.com"
FLAG = "PAYPAL_LIVE_REFUND_ADAPTER_ENABLED"


class RefundGatewayError(ValueError):
    pass


def require(condition):
    if not condition:
        raise RefundGatewayError("Evidencia PayPal no verificable.")


def identifier(value):
    require(isinstance(value, str) and bool(re.fullmatch(r"[A-Za-z0-9_-]{1,64}", value)))
    return value


def merchant_fingerprint(merchant):
    return hashlib.sha256(f"beatscloud:paypal:v1:LIVE:{identifier(merchant)}".encode("ascii")).hexdigest()


def enabled():
    require(getattr(settings, FLAG, False) is True
            and getattr(settings, "PAYPAL_SUBSCRIPTION_REFUND_PROCESSING_ENABLED", False) is True
            and getattr(settings, "PAYPAL_SANDBOX_ENABLED", False) is False)
    require(not connection.in_atomic_block and connection.get_autocommit())


def amount_matches(data, minor):
    # Exact USD amount; no binary floating point or current exchange rate.
    return isinstance(data, dict) and data.get("currency_code") == "USD" and data.get("value") == usd_value(minor)


def capture_link(payload, capture_id):
    links = payload.get("links")
    if not isinstance(links, list):
        return False
    ups = [x for x in links if isinstance(x, dict) and x.get("rel") == "up"]
    if len(ups) != 1 or ups[0].get("method") != "GET" or not isinstance(ups[0].get("href"), str):
        return False
    try:
        u = urlsplit(ups[0]["href"])
        return (u.scheme == "https" and u.netloc in ("api.paypal.com", "api-m.paypal.com")
                and u.path == "/v2/payments/captures/" + capture_id and not u.query and not u.fragment)
    except ValueError:
        return False


class PayPalSubscriptionRefundGateway:
    """One gateway per immutable original capture; caller must be trusted server code."""
    def __init__(self, *, reservation, client_id, client_secret, merchant_id):
        enabled()
        capture = reservation.capture
        self.merchant_id = identifier(merchant_id)
        self.fingerprint = merchant_fingerprint(merchant_id)
        require(capture.provider == "PAYPAL" and capture.environment == "LIVE"
                and capture.status == "CAPTURED" and capture.currency == "USD"
                and capture.merchant_fingerprint == self.fingerprint
                and capture.amount_minor == reservation.amount_minor
                and capture.order.kind == "SUBSCRIPTION" and capture.order.status == "FULFILLED"
                and capture.order.commercial_fulfilled_attempt_id == capture.pk)
        self.capture_id = identifier(capture.capture_reference)
        self.order_id = identifier(capture.provider_reference)
        self.attempt_id = str(capture.public_id)
        self.request_id = str(reservation.request_id)
        require(UUID(self.request_id).int != 0)
        self.minor = reservation.amount_minor
        usd_value(self.minor)
        require(all(isinstance(x, str) and 1 <= len(x) <= 2048 and all(33 <= ord(c) <= 126 for c in x)
                    for x in (client_id, client_secret)))
        self._credentials = (client_id, client_secret)
        self._session = requests.Session()
        self._session.trust_env = False
        self._submitted = False

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self._session.close()

    def _request(self, method, path, allowed, **kwargs):
        enabled()
        try:
            response = self._session.request(method, BASE + path, timeout=(5, 25),
                allow_redirects=False, verify=True, **kwargs)
            require(response.status_code in allowed)
            data = response.json()
        except (requests.RequestException, ValueError):
            raise RefundGatewayError("Respuesta PayPal no confirmada.") from None
        require(isinstance(data, dict))
        return data

    def _api(self, method, path, allowed=(200,), request_id=None, body=None):
        token = self._request("POST", "/v1/oauth2/token", (200,), auth=self._credentials,
                              data={"grant_type": "client_credentials"},
                              headers={"Accept": "application/json"})
        value = token.get("access_token")
        require(isinstance(value, str) and 1 <= len(value) <= 8192 and all(33 <= ord(c) <= 126 for c in value)
                and str(token.get("token_type", "")).lower() == "bearer")
        headers = {"Authorization": "Bearer " + value, "Accept": "application/json", "Prefer": "return=representation"}
        kwargs = {}
        if request_id is not None:
            headers["PayPal-Request-Id"] = request_id
        if body is not None:
            kwargs["json"] = body
        return self._request(method, path, allowed, headers=headers, **kwargs)

    def _original(self, before=False):
        order = self._api("GET", "/v2/checkout/orders/" + self.order_id)
        require(order.get("id") == self.order_id and order.get("intent") == "CAPTURE" and order.get("status") == "COMPLETED")
        units = order.get("purchase_units")
        require(isinstance(units, list) and len(units) == 1 and isinstance(units[0], dict))
        unit = units[0]
        payee, payments = unit.get("payee"), unit.get("payments")
        require(isinstance(payee, dict) and payee.get("merchant_id") == self.merchant_id
                and unit.get("reference_id") == self.attempt_id and unit.get("custom_id") == self.attempt_id
                and amount_matches(unit.get("amount"), self.minor) and isinstance(payments, dict))
        captures = payments.get("captures")
        require(isinstance(captures, list) and len(captures) == 1 and isinstance(captures[0], dict))
        capture = captures[0]
        require(capture.get("id") == self.capture_id and capture.get("final_capture") is True
                and amount_matches(capture.get("amount"), self.minor))
        if before:
            require(capture.get("status") == "COMPLETED" and not payments.get("refunds"))
        detail = self._api("GET", "/v2/payments/captures/" + self.capture_id)
        require(detail.get("id") == self.capture_id and amount_matches(detail.get("amount"), self.minor)
                and detail.get("status") == capture.get("status"))
        return detail.get("status")

    def _normalize(self, data, expected=None):
        reference = identifier(data.get("id"))
        require(expected is None or reference == expected)
        require(amount_matches(data.get("amount"), self.minor) and capture_link(data, self.capture_id)
                and data.get("status") in ("PENDING", "COMPLETED"))
        return dict(environment="LIVE", merchant_fingerprint=self.fingerprint,
                    capture_reference=self.capture_id, currency="USD", amount_minor=self.minor,
                    refund_reference=reference, status=data["status"])

    def submit(self, *, request_id, capture_reference, amount_minor, merchant_fingerprint):
        enabled()
        require(not self._submitted and request_id == self.request_id and capture_reference == self.capture_id
                and type(amount_minor) is int and amount_minor == self.minor and merchant_fingerprint == self.fingerprint)
        self._submitted = True
        self._original(before=True)
        result = self._api("POST", "/v2/payments/captures/" + self.capture_id + "/refund", (200, 201),
                           request_id=request_id, body={"amount": {"currency_code": "USD", "value": usd_value(self.minor)}})
        return self._normalize(result)

    def lookup(self, reference):
        enabled()
        reference = identifier(reference)
        data = self._api("GET", "/v2/payments/refunds/" + reference)
        result = self._normalize(data, reference)
        state = self._original()
        if result["status"] == "COMPLETED":
            require(state == "REFUNDED")
        else:
            require(state in ("COMPLETED", "PENDING", "REFUNDED"))
        return result
