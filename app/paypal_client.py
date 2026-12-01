"""PayPal Orders v2 transport. Sandbox only; no local state or fulfillment."""
import hashlib
import re
from urllib.parse import urlsplit

import requests


class PayPalError(RuntimeError):
    """Safe error; any ambiguous response requires reconciliation."""

    def __init__(self, *args, diagnostics=None):
        super().__init__(*args)
        self.diagnostics = dict(diagnostics or {})


BASE_URL = "https://api-m.sandbox.paypal.com"
IDENTIFIER = re.compile(r"[A-Za-z0-9_-]{1,64}")
REQUEST_ID = re.compile(r"[A-Za-z0-9_-]{1,38}")


def _identifier(value, pattern=IDENTIFIER):
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise PayPalError("Identificador PayPal invalido.")
    return value


def _secret(value):
    if not isinstance(value, str) or not value or len(value) > 1024 or not value.isascii() or any(c.isspace() or ord(c) < 33 or ord(c) == 127 for c in value):
        raise PayPalError("Credenciales PayPal invalidas.")
    return value


def _return_url(value):
    if not isinstance(value, str) or not value.isascii() or any(c.isspace() or c == '\\' for c in value):
        raise PayPalError("URL de retorno invalida.")
    try:
        url = urlsplit(value)
        if url.scheme != "https" or not url.hostname or url.username is not None or url.password is not None or url.fragment or url.port not in (None, 443):
            raise ValueError()
    except ValueError:
        raise PayPalError("URL de retorno invalida.") from None
    return value


def usd_value(amount_minor):
    if type(amount_minor) is not int or not 1 <= amount_minor <= 99_999_999_999:
        raise PayPalError("Importe USD invalido.")
    return f"{amount_minor // 100}.{amount_minor % 100:02d}"



def _paypal_http_diagnostics(response):
    """Extract bounded technical metadata only."""
    result = {
        "category": "HTTP_ERROR",
        "http_status": response.status_code,
    }

    try:
        data = response.json()
    except ValueError:
        return result

    if not isinstance(data, dict):
        return result

    name = data.get("name")

    if isinstance(name, str) and re.fullmatch(
        r"[A-Z][A-Z0-9_]{0,79}", name
    ):
        result["name"] = name

    debug_id = data.get("debug_id")

    if isinstance(debug_id, str) and re.fullmatch(
        r"[a-fA-F0-9]{8,64}", debug_id
    ):
        result["debug_id"] = debug_id

    issues = []
    details = data.get("details")

    if isinstance(details, list):
        for detail in details[:10]:
            if not isinstance(detail, dict):
                continue

            issue = detail.get("issue")

            if isinstance(issue, str) and re.fullmatch(
                r"[A-Z][A-Z0-9_]{0,79}", issue
            ):
                issues.append(issue)

    if issues:
        result["issues"] = issues

    return result


class PayPalSandboxClient:
    """Explicit Sandbox credentials; no fallback to production or automatic retry."""

    def __init__(self, *, client_id, client_secret, merchant_id):
        self._client_id = _secret(client_id)
        self._client_secret = _secret(client_secret)
        self.merchant_id = _identifier(merchant_id)
        self.merchant_fingerprint = hashlib.sha256(
            f"beatscloud:paypal:v1:TEST:{self.merchant_id}".encode("ascii")
        ).hexdigest()
        self._session = requests.Session()
        self._session.trust_env = False

    def close(self):
        self._session.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def _request(self, method, path, *, allowed, **kwargs):
        if path == "/v1/oauth2/token":
            operation = "AUTHENTICATE"
        elif path == "/v2/checkout/orders":
            operation = "CREATE_ORDER"
        elif path.endswith("/capture"):
            operation = "CAPTURE_ORDER"
        else:
            operation = "GET_ORDER"

        try:
            response = self._session.request(method, BASE_URL + path,
                timeout=(5, 25), allow_redirects=False, **kwargs)
        except requests.RequestException as exc:
            category = (
                "TIMEOUT"
                if isinstance(exc, requests.Timeout)
                else "CONNECTION_ERROR"
                if isinstance(exc, requests.ConnectionError)
                else "REQUEST_ERROR"
            )
            raise PayPalError(
                "Comunicacion PayPal no confirmada.",
                diagnostics={
                    "operation": operation,
                    "category": category,
                },
            ) from None

        if response.status_code not in allowed:
            diagnostics = _paypal_http_diagnostics(response)
            diagnostics["operation"] = operation

            raise PayPalError(
                "Respuesta PayPal no confirmada.",
                diagnostics=diagnostics,
            ) from None

        try:
            data = response.json()
        except ValueError:
            raise PayPalError(
                "Respuesta PayPal invalida.",
                diagnostics={
                    "operation": operation,
                    "category": "INVALID_JSON",
                    "http_status": response.status_code,
                },
            ) from None

        if not isinstance(data, dict):
            raise PayPalError(
                "Respuesta PayPal invalida.",
                diagnostics={
                    "operation": operation,
                    "category": "INVALID_RESPONSE",
                    "http_status": response.status_code,
                },
            )

        return data

    def authenticate(self):
        data = self._request("POST", "/v1/oauth2/token", allowed=(200,),
            auth=(self._client_id, self._client_secret),
            data={"grant_type": "client_credentials"},
            headers={"Accept": "application/json", "Content-Type": "application/x-www-form-urlencoded"})
        token = data.get("access_token")
        if (not isinstance(token, str) or not token or len(token) > 4096 or not token.isascii()
            or any(ord(c) < 33 or ord(c) == 127 for c in token)
            or str(data.get("token_type", "")).lower() != "bearer"):
            raise PayPalError("Autenticacion PayPal invalida.")
        return token

    def _orders(self, method, path, *, allowed, request_id=None, body=None):
        if request_id is not None:
            _identifier(request_id, REQUEST_ID)
        headers = {"Authorization": "Bearer " + self.authenticate(),
                   "Accept": "application/json", "Prefer": "return=representation"}
        kwargs = {}
        if request_id is not None:
            headers["PayPal-Request-Id"] = request_id
        if body is not None:
            kwargs["json"] = body
        return self._request(method, path, allowed=allowed, headers=headers, **kwargs)

    def create_order(self, *, reference, amount_minor, return_url, cancel_url, request_id):
        _identifier(reference)
        _identifier(request_id, REQUEST_ID)
        body = {"intent": "CAPTURE", "purchase_units": [{
            "reference_id": reference,
            "custom_id": reference,
            "payee": {"merchant_id": self.merchant_id},
            "amount": {"currency_code": "USD", "value": usd_value(amount_minor)},
        }], "payment_source": {"paypal": {"experience_context": {
            "shipping_preference": "NO_SHIPPING", "user_action": "PAY_NOW",
            "return_url": _return_url(return_url), "cancel_url": _return_url(cancel_url),
        }}}}
        data = self._orders("POST", "/v2/checkout/orders", allowed=(200, 201), request_id=request_id, body=body)
        _identifier(data.get("id"))
        return data

    def get_order(self, order_id):
        order_id = _identifier(order_id)
        data = self._orders("GET", "/v2/checkout/orders/" + order_id, allowed=(200,))
        if data.get("id") != order_id:
            raise PayPalError("Identidad PayPal no coincide.")
        return data

    def capture_order(self, *, order_id, request_id):
        order_id = _identifier(order_id)
        _identifier(request_id, REQUEST_ID)
        data = self._orders("POST", "/v2/checkout/orders/" + order_id + "/capture",
                            allowed=(200, 201), request_id=request_id, body={})
        if data.get("id") != order_id:
            raise PayPalError("Identidad PayPal no coincide.")
        return data
