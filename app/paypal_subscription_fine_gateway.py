"""Gated Orders v2 adapter; no public endpoint or live caller is installed."""
import re
from urllib.parse import urlsplit, parse_qs
import requests
from django.conf import settings
from django.db import connection
from .paypal_client import usd_value
from .paypal_subscription_refund_gateway import merchant_fingerprint

BASE = "https://api-m.paypal.com"
FLAG = "PAYPAL_LIVE_FINE_ADAPTER_ENABLED"

class FineGatewayError(ValueError):
    pass


def require(condition):
    if not condition:
        raise FineGatewayError("Evidencia PayPal no verificable.")


def identifier(value):
    require(isinstance(value, str) and bool(re.fullmatch(r"[A-Za-z0-9_-]{1,64}", value)))
    return value


def enabled():
    require(all(getattr(settings, k, False) is True for k in (FLAG,
        "PAYPAL_SUBSCRIPTION_FINE_RESERVATION_ENABLED", "PAYPAL_SUBSCRIPTION_FINE_QUOTE_ENABLED",
        "PAYPAL_SUBSCRIPTION_FINE_ORDER_ENABLED", "PAYPAL_SUBSCRIPTION_FINE_CAPTURE_ENABLED")))
    require(getattr(settings, "PAYPAL_SANDBOX_ENABLED", False) is False)
    require(not connection.in_atomic_block and connection.get_autocommit())


def amount_matches(data, minor):
    return isinstance(data, dict) and data.get("currency_code") == "USD" and data.get("value") == usd_value(minor)


def callback(value):
    require(isinstance(value, str) and not any(ord(c) < 33 or ord(c) > 126 for c in value))
    u = urlsplit(value)
    require(u.scheme == "https" and u.hostname and u.username is None and u.password is None and not u.fragment)
    return value


class PayPalSubscriptionFineGateway:
    """Trusted server adapter bound to one accepted intent and original merchant."""
    def __init__(self, *, intent, client_id, client_secret, merchant_id, return_url, cancel_url):
        enabled()
        self.merchant_id = identifier(merchant_id)
        self.fingerprint = merchant_fingerprint(merchant_id)
        reservation = intent.reservation
        original = reservation.obligation.order
        capture = original.commercial_fulfilled_attempt
        require(original.kind == "SUBSCRIPTION" and original.status == "FULFILLED"
                and capture.provider == "PAYPAL" and capture.environment == "LIVE" and capture.status == "CAPTURED"
                and capture.merchant_fingerprint == self.fingerprint and capture.order_id == original.pk
                and original.commercial_fulfilled_attempt_id == capture.pk
                and intent.currency == "USD" and intent.amount_clp == reservation.amount_clp == reservation.obligation.fine_amount_clp)
        self.minor = intent.amount_minor
        usd_value(self.minor)
        require(reservation.request_id.int != 0)
        self.custom = "fine-" + reservation.request_id.hex
        self.capture_request = "capf-" + reservation.request_id.hex
        self.return_url, self.cancel_url = callback(return_url), callback(cancel_url)
        require(self.return_url != self.cancel_url)
        require(all(isinstance(x, str) and 1 <= len(x) <= 2048 and all(33 <= ord(c) <= 126 for c in x)
                    for x in (client_id, client_secret)))
        self._credentials = (client_id, client_secret)
        self._session = requests.Session()
        self._session.trust_env = False
        self._created = self._captured = False
        self.approval_url = None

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
            raise FineGatewayError("Respuesta PayPal no confirmada.") from None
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

    def _terms(self, custom_id, amount_minor, currency, merchant_fingerprint, environment):
        require(custom_id == self.custom and type(amount_minor) is int and amount_minor == self.minor
                and currency == "USD" and merchant_fingerprint == self.fingerprint and environment == "LIVE")

    def _normalize(self, raw, reference):
        require(raw.get("id") == reference and raw.get("intent") == "CAPTURE")
        state = raw.get("status")
        require(state in ("CREATED", "PAYER_ACTION_REQUIRED", "APPROVED", "COMPLETED"))
        units = raw.get("purchase_units")
        require(isinstance(units, list) and len(units) == 1 and isinstance(units[0], dict))
        unit = units[0]
        payee = unit.get("payee")
        require(isinstance(payee, dict) and payee.get("merchant_id") == self.merchant_id
                and unit.get("reference_id") == self.custom and unit.get("custom_id") == self.custom
                and amount_matches(unit.get("amount"), self.minor))
        payments = unit.get("payments", {})
        require(isinstance(payments, dict) and not payments.get("authorizations") and not payments.get("refunds"))
        captures = payments.get("captures", [])
        require(isinstance(captures, list))
        normalized = []
        for c in captures:
            require(isinstance(c, dict) and amount_matches(c.get("amount"), self.minor))
            normalized.append(dict(capture_reference=identifier(c.get("id")), status=c.get("status"),
                final_capture=c.get("final_capture"), amount_minor=self.minor, currency="USD", refunds=[]))
        return dict(provider_reference=reference, custom_id=self.custom, amount_minor=self.minor,
            currency="USD", merchant_fingerprint=self.fingerprint, environment="LIVE", status=state, captures=normalized)

    def _approval(self, raw, reference):
        links = raw.get("links")
        require(isinstance(links, list))
        links = [x for x in links if isinstance(x, dict) and x.get("rel") in ("approve", "payer-action")]
        require(len(links) == 1 and links[0].get("method") == "GET")
        href = links[0].get("href")
        require(isinstance(href, str))
        u = urlsplit(href)
        require(u.scheme == "https" and u.netloc == "www.paypal.com" and u.path == "/checkoutnow"
                and not u.fragment and parse_qs(u.query).get("token") == [reference])
        return href

    def create(self, *, request_id, **terms):
        enabled(); self._terms(**terms)
        require(request_id == self.custom and not self._created)
        self._created = True
        raw = self._api("POST", "/v2/checkout/orders", (200,201), request_id=request_id, body={
            "intent":"CAPTURE", "purchase_units":[{"reference_id":self.custom, "custom_id":self.custom,
            "payee":{"merchant_id":self.merchant_id}, "amount":{"currency_code":"USD", "value":usd_value(self.minor)}}],
            "payment_source":{"paypal":{"experience_context":{"shipping_preference":"NO_SHIPPING",
            "user_action":"PAY_NOW", "return_url":self.return_url, "cancel_url":self.cancel_url}}}})
        ref = identifier(raw.get("id"))
        require(raw.get("status") in ("CREATED", "PAYER_ACTION_REQUIRED"))
        approval = self._approval(raw, ref)
        result = self.lookup(provider_reference=ref, **terms)
        require(result["status"] in ("CREATED", "PAYER_ACTION_REQUIRED") and result["captures"] == [])
        self.approval_url = approval
        return dict(result, status="CREATED", request_id=request_id)

    def lookup(self, *, provider_reference, **terms):
        enabled(); self._terms(**terms)
        ref = identifier(provider_reference)
        raw = self._api("GET", "/v2/checkout/orders/" + ref)
        return self._normalize(raw, ref)

    def capture(self, *, request_id, provider_reference, **terms):
        enabled(); self._terms(**terms)
        require(request_id == self.capture_request and not self._captured)
        ref = identifier(provider_reference)
        self._captured = True
        before = self.lookup(provider_reference=ref, **terms)
        require(before["status"] == "APPROVED" and before["captures"] == [])
        self._api("POST", "/v2/checkout/orders/" + ref + "/capture", (200,201), request_id=request_id, body={})
        return self.lookup(provider_reference=ref, **terms)
