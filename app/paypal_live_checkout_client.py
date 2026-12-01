"""LIVE Orders v2 transport for cart and subscription purchases.
Internal only: a separate durable claim/confirmation service must own all calls.
No database writes, public routes, implicit retries, or commercial delivery here.
"""
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import hashlib
import re
from urllib.parse import urlsplit, parse_qs
from uuid import UUID
import requests
from django.conf import settings
from django.db import connection
from .paypal_client import PayPalError, usd_value
from beatcloud.paypal_live_settings import _callback, _credential

BASE = "https://api-m.paypal.com"
FLAG = "PAYPAL_LIVE_CHECKOUT_ADAPTER_ENABLED"


def require(condition):
    if not condition:
        raise PayPalError("Evidencia comercial PayPal no verificable.")


def identifier(value):
    require(isinstance(value, str) and bool(re.fullmatch(r"[A-Za-z0-9_-]{1,64}", value)))
    return value


def enabled(kind):
    require(kind in ("CART", "SUBSCRIPTION"))
    require(all(getattr(settings, k, False) is True for k in
                ("PAYPAL_LIVE_ENABLED", "PAYPAL_LIVE_CONFIG_READY", FLAG,
                 "PAYPAL_COMMERCIAL_FULFILLMENT_ENABLED")))
    require(getattr(settings, "PAYPAL_SANDBOX_ENABLED", None) is False)
    if kind == "SUBSCRIPTION":
        require(getattr(settings, "PAYPAL_SUBSCRIPTION_ACTIVATION_ENABLED", False) is True)
    require(not connection.in_atomic_block and connection.get_autocommit())


def merchant_fingerprint(merchant):
    return hashlib.sha256(f"beatscloud:paypal:v1:LIVE:{identifier(merchant)}".encode("ascii")).hexdigest()


def amount_matches(value, minor):
    return isinstance(value, dict) and value.get("currency_code") == "USD" and value.get("value") == usd_value(minor)


class PayPalLiveCheckoutClient:
    def __init__(self, *, attempt):
        order = attempt.order
        self.kind = order.kind
        enabled(self.kind)
        self.merchant_id = identifier(getattr(settings, "PAYPAL_LIVE_MERCHANT_ID", None))
        self.merchant_fingerprint = merchant_fingerprint(self.merchant_id)
        require(attempt.provider == "PAYPAL" and attempt.environment == "LIVE" and attempt.currency == "USD"
                and order.currency == "CLP" and attempt.order_id == order.pk
                and attempt.merchant_fingerprint == self.merchant_fingerprint
                and isinstance(attempt.public_id, UUID) and attempt.public_id.int != 0)
        self.reference = str(attempt.public_id)
        self.minor = attempt.amount_minor
        usd_value(self.minor)
        try:
            rate = attempt.exchange_rate_clp_per_usd
            require(isinstance(rate, Decimal) and rate.is_finite() and Decimal(1) <= rate <= Decimal(100000)
                    and rate.as_tuple().exponent >= -6 and type(order.amount_clp) is int
                    and 1 <= order.amount_clp <= 99999999)
            require(int((Decimal(order.amount_clp)*100/rate).quantize(Decimal(1), rounding=ROUND_HALF_UP)) == self.minor)
        except (InvalidOperation, ArithmeticError):
            raise PayPalError("Importe comercial inconsistente.") from None
        self.status, self.order_status = attempt.status, order.status
        self.provider_reference = identifier(attempt.provider_reference) if attempt.provider_reference else None
        self.return_url = getattr(settings, "PAYPAL_LIVE_RETURN_URL", None)
        self.cancel_url = getattr(settings, "PAYPAL_LIVE_CANCEL_URL", None)
        require(_callback(self.return_url) and _callback(self.cancel_url) and self.return_url != self.cancel_url)
        client = getattr(settings, "PAYPAL_LIVE_CLIENT_ID", None)
        secret = getattr(settings, "PAYPAL_LIVE_CLIENT_SECRET", None)
        require(_credential(client) and _credential(secret)
                and client != getattr(settings, "PAYPAL_SANDBOX_CLIENT_ID", "")
                and secret != getattr(settings, "PAYPAL_SANDBOX_CLIENT_SECRET", ""))
        self._credentials = (client, secret)
        self._session = requests.Session()
        self._session.trust_env = False
        self._created = self._captured = False

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self._session.close()

    def _request(self, method, path, allowed, **kwargs):
        enabled(self.kind)
        try:
            response = self._session.request(method, BASE + path, timeout=(5,25),
                allow_redirects=False, verify=True, **kwargs)
            require(response.status_code in allowed)
            data = response.json()
        except (requests.RequestException, ValueError):
            raise PayPalError("Respuesta comercial PayPal no confirmada.") from None
        require(isinstance(data, dict))
        return data

    def _api(self, method, path, allowed=(200,), request_id=None, body=None):
        token = self._request("POST", "/v1/oauth2/token", (200,), auth=self._credentials,
            data={"grant_type":"client_credentials"}, headers={"Accept":"application/json"})
        value = token.get("access_token")
        require(isinstance(value, str) and 1 <= len(value) <= 8192
                and all(33 <= ord(c) <= 126 for c in value)
                and str(token.get("token_type", "")).lower() == "bearer")
        headers = {"Authorization":"Bearer "+value, "Accept":"application/json", "Prefer":"return=representation"}
        kwargs = {}
        if request_id is not None:
            headers["PayPal-Request-Id"] = request_id
        if body is not None:
            kwargs["json"] = body
        return self._request(method, path, allowed, headers=headers, **kwargs)

    def create_order(self):
        enabled(self.kind)
        require(self.status == "STARTING" and self.order_status == "OPEN" and self.provider_reference is None and not self._created)
        self._created = True
        raw = self._api("POST", "/v2/checkout/orders", (200,201), request_id=self.reference, body={
            "intent":"CAPTURE", "purchase_units":[{"reference_id":self.reference, "custom_id":self.reference,
            "payee":{"merchant_id":self.merchant_id}, "amount":{"currency_code":"USD", "value":usd_value(self.minor)}}],
            "payment_source":{"paypal":{"experience_context":{"shipping_preference":"NO_SHIPPING",
            "user_action":"PAY_NOW", "return_url":self.return_url, "cancel_url":self.cancel_url}}}})
        identifier(raw.get("id"))
        # Caller must persist this reference BEFORE validating approval URL and GET.
        return raw

    def approval_url(self, raw):
        require(isinstance(raw, dict) and raw.get("status") in ("CREATED", "PAYER_ACTION_REQUIRED"))
        ref = identifier(raw.get("id"))
        require(ref == self.provider_reference)
        links = raw.get("links")
        require(isinstance(links, list))
        links = [x for x in links if isinstance(x, dict) and x.get("rel") in ("approve", "payer-action")]
        require(len(links) == 1 and links[0].get("method") == "GET")
        href = links[0].get("href")
        require(isinstance(href, str) and href.isascii() and all(33 <= ord(c) <= 126 and c != chr(92) for c in href))
        try:
            u = urlsplit(href)
            query = parse_qs(u.query, keep_blank_values=True, max_num_fields=20)
            require(u.scheme == "https" and u.netloc == "www.paypal.com" and u.path == "/checkoutnow"
                    and not u.fragment and query.get("token") == [ref])
        except ValueError:
            raise PayPalError("Enlace PayPal invalido.") from None
        return href

    def _unit(self, raw):
        require(isinstance(raw, dict) and raw.get("id") == self.provider_reference and raw.get("intent") == "CAPTURE")
        units = raw.get("purchase_units")
        require(isinstance(units, list) and len(units) == 1 and isinstance(units[0], dict))
        unit = units[0]
        payee = unit.get("payee")
        require(isinstance(payee, dict) and payee.get("merchant_id") == self.merchant_id
                and unit.get("reference_id") == self.reference and unit.get("custom_id") == self.reference
                and amount_matches(unit.get("amount"), self.minor))
        return unit

    def get_order(self):
        enabled(self.kind)
        ref = identifier(self.provider_reference)
        raw = self._api("GET", "/v2/checkout/orders/"+ref)
        self._unit(raw)
        return raw

    def confirmed_capture(self, raw):
        unit = self._unit(raw)
        payments = unit.get("payments")
        require(raw.get("status") == "COMPLETED" and isinstance(payments, dict)
                and not payments.get("authorizations") and not payments.get("refunds"))
        captures = payments.get("captures")
        require(isinstance(captures, list) and len(captures) == 1 and isinstance(captures[0], dict))
        c = captures[0]
        require(c.get("status") == "COMPLETED" and c.get("final_capture") is True
                and amount_matches(c.get("amount"), self.minor))
        return identifier(c.get("id"))

    def capture_order(self):
        enabled(self.kind)
        # The future orchestrator must durably claim exactly once before constructing this client.
        require(self.status == "REVIEW_REQUIRED" and self.order_status == "REVIEW_REQUIRED" and not self._captured)
        ref = identifier(self.provider_reference)
        self._captured = True
        before = self.get_order()
        require(before.get("status") == "APPROVED" and not self._unit(before).get("payments"))
        response = self._api("POST", "/v2/checkout/orders/"+ref+"/capture", (200,201),
                             request_id="c-"+self.reference, body={})
        require(response.get("id") == ref)
        return self.confirmed_capture(self.get_order())
