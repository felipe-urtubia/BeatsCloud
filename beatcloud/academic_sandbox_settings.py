"""Academic deployment preflight. Disabled by default; strict TEST deployment."""
from .paypal_live_settings import LIVE_FLAGS

BLOCKED_FLAGS = ('PAYPAL_LIVE_ENABLED', *LIVE_FLAGS,
    'SUBSCRIPTION_REFUND_SDK_LIVE_ENABLED', 'SUBSCRIPTION_REFUND_LIVE_APPROVED',
    'SUBSCRIPTION_FINE_SDK_LIVE_ENABLED', 'SUBSCRIPTION_FINE_LIVE_APPROVED')


def validate_academic_environment(env):
    def need(ok, field):
        if not ok:
            raise ValueError('Academic environment rejected: ' + field)
    mode = env.get('BEATSCLOUD_ACADEMIC_SANDBOX', 'false')
    need(mode in ('true', 'false'), 'BEATSCLOUD_ACADEMIC_SANDBOX')
    if mode == 'false':
        return False
    need(env.get('DJANGO_DEBUG', '').strip().lower() == 'false', 'DJANGO_DEBUG')
    need(env.get('TRANSBANK_INTEGRATION_TYPE') == 'TEST', 'TRANSBANK_INTEGRATION_TYPE')
    for field in BLOCKED_FLAGS:
        need(env.get(field, 'false') == 'false', field)
    for field in ('PAYPAL_LIVE_CLIENT_ID', 'PAYPAL_LIVE_CLIENT_SECRET', 'PAYPAL_LIVE_MERCHANT_ID'):
        need(not env.get(field), field)
    need(env.get('FRONTEND_URL', '').rstrip('/') == 'https://beats-cloud.vercel.app', 'FRONTEND_URL')
    need(env.get('RENDER_EXTERNAL_HOSTNAME') == 'beatscloud.onrender.com', 'RENDER_EXTERNAL_HOSTNAME')
    # The runtime check validates the complete effective configuration at startup.
    need(env.get('PAYPAL_SANDBOX_ENABLED', 'false') in ('true', 'false'), 'PAYPAL_SANDBOX_ENABLED')
    return True


def validate_effective_academic_environment(settings, env, *, webpay_test):
    """Reject ambiguous flags or a partially configured academic activation."""
    if settings.BEATSCLOUD_ACADEMIC_SANDBOX is not True:
        return
    expected = env.get('PAYPAL_SANDBOX_ENABLED', 'false') == 'true'
    if settings.PAYPAL_SANDBOX_ENABLED is not expected:
        raise ValueError('Academic environment rejected: effective Sandbox flag')
    if (settings.DEBUG is not False or settings.TRANSBANK_INTEGRATION_TYPE != webpay_test
            or webpay_test is None or any(getattr(settings, f, False) is not False for f in BLOCKED_FLAGS)
            or any(getattr(settings, f, '') for f in ('PAYPAL_LIVE_CLIENT_ID', 'PAYPAL_LIVE_CLIENT_SECRET', 'PAYPAL_LIVE_MERCHANT_ID'))):
        raise ValueError('Academic environment rejected: effective TEST safeguards')
    if expected:
        from .academic_sandbox_runtime import academic_sandbox_allowed
        if not academic_sandbox_allowed(settings, webpay_test=webpay_test):
            raise ValueError('Academic environment rejected: effective Sandbox configuration')
