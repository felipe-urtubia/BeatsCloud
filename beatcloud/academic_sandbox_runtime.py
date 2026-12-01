"""Common runtime guard for the existing academic deployment. No provider or DB calls."""
import re
from .academic_sandbox_settings import BLOCKED_FLAGS

FRONT = 'https://beats-cloud.vercel.app'
HOST = 'beatscloud.onrender.com'


def academic_sandbox_allowed(settings, *, webpay_test):
    if not (getattr(settings, 'BEATSCLOUD_ACADEMIC_SANDBOX', False) is True
            and getattr(settings, 'DEBUG', None) is False
            and getattr(settings, 'PAYPAL_SANDBOX_ENABLED', False) is True
            and getattr(settings, 'TRANSBANK_INTEGRATION_TYPE', None) == webpay_test
            and webpay_test is not None
            and getattr(settings, 'FRONTEND_URL', None) == FRONT
            and getattr(settings, 'BEATSCLOUD_ACADEMIC_RENDER_HOST', None) == HOST
            and getattr(settings, 'SESSION_COOKIE_SECURE', None) is True
            and getattr(settings, 'CSRF_COOKIE_SECURE', None) is True
            and all(getattr(settings, flag, False) is False for flag in BLOCKED_FLAGS)):
        return False
    if any(getattr(settings, field, '') for field in ('PAYPAL_LIVE_CLIENT_ID', 'PAYPAL_LIVE_CLIENT_SECRET', 'PAYPAL_LIVE_MERCHANT_ID')):
        return False
    client = getattr(settings, 'PAYPAL_SANDBOX_CLIENT_ID', '')
    secret = getattr(settings, 'PAYPAL_SANDBOX_CLIENT_SECRET', '')
    merchant = getattr(settings, 'PAYPAL_SANDBOX_MERCHANT_ID', '')
    return (all(isinstance(v, str) and 1 <= len(v) <= 1024 and all(33 <= ord(c) <= 126 for c in v) for v in (client, secret))
            and client != secret and isinstance(merchant, str)
            and re.fullmatch(r'[A-Za-z0-9_-]{1,64}', merchant) is not None
            and getattr(settings, 'PAYPAL_SANDBOX_CLP_PER_USD', None) == '1000'
            and getattr(settings, 'PAYPAL_SANDBOX_RETURN_URL', None) == FRONT + '/?tab=carrito&paypal_demo=return'
            and getattr(settings, 'PAYPAL_SANDBOX_CANCEL_URL', None) == FRONT + '/?tab=carrito&paypal_demo=cancel')


def academic_runtime_ready():
    from django.conf import settings
    from transbank.common.integration_type import IntegrationType
    return academic_sandbox_allowed(settings, webpay_test=IntegrationType.TEST)
