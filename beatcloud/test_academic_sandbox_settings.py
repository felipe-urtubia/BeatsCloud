import unittest
from .academic_sandbox_settings import validate_academic_environment as validate, BLOCKED_FLAGS


def sample():
    return dict(BEATSCLOUD_ACADEMIC_SANDBOX='true', DJANGO_DEBUG='false',
        TRANSBANK_INTEGRATION_TYPE='TEST', FRONTEND_URL='https://beats-cloud.vercel.app',
        RENDER_EXTERNAL_HOSTNAME='beatscloud.onrender.com')


class AcademicConfigTests(unittest.TestCase):
    def reject(self, **changes):
        with self.assertRaises(ValueError):
            validate(dict(sample(), **changes))
    def test_default_disabled(self): self.assertFalse(validate({}))
    def test_explicit_disabled(self): self.assertFalse(validate({'BEATSCLOUD_ACADEMIC_SANDBOX':'false'}))
    def test_valid(self): self.assertTrue(validate(sample()))
    def test_invalid_mode(self): self.reject(BEATSCLOUD_ACADEMIC_SANDBOX='TRUE')
    def test_debug(self): self.reject(DJANGO_DEBUG='true')
    def test_webpay_live(self): self.reject(TRANSBANK_INTEGRATION_TYPE='LIVE')
    def test_webpay_missing(self): self.reject(TRANSBANK_INTEGRATION_TYPE='')
    def test_all_live_flags(self):
        for field in BLOCKED_FLAGS:
            with self.subTest(field=field): self.reject(**{field:'true'})
    def test_ambiguous_flag(self): self.reject(PAYPAL_LIVE_ENABLED='TRUE')
    def test_live_credentials(self):
        for field in ('PAYPAL_LIVE_CLIENT_ID','PAYPAL_LIVE_CLIENT_SECRET','PAYPAL_LIVE_MERCHANT_ID'):
            with self.subTest(field=field): self.reject(**{field:'example'})
    def test_explicit_sandbox(self): self.assertTrue(validate(dict(sample(), PAYPAL_SANDBOX_ENABLED='true')))
    def test_invalid_sandbox_flag(self): self.reject(PAYPAL_SANDBOX_ENABLED='TRUE')
    def test_other_frontend(self): self.reject(FRONTEND_URL='https://localhost')
    def test_other_backend(self): self.reject(RENDER_EXTERNAL_HOSTNAME='other.onrender.com')
    def test_existing_services_preserved(self):
        self.assertTrue(validate(dict(sample(), R2_UPLOADS_ENABLED='true', EMAIL_BACKEND='smtp', DB_NAME='existing_demo')))


from .academic_sandbox_settings import validate_effective_academic_environment as effective
from .test_academic_sandbox_runtime import sample as runtime_sample

class AcademicStartupTests(unittest.TestCase):
    def check(self, **changes):
        s = runtime_sample(); vars(s).update(changes)
        effective(s, {'PAYPAL_SANDBOX_ENABLED':'true'}, webpay_test='TEST')
    def test_enabled(self): self.check()
    def test_disabled(self):
        s = runtime_sample(); s.PAYPAL_SANDBOX_ENABLED = False
        effective(s, {}, webpay_test='TEST')
    def test_disabled_legacy(self): self.check(BEATSCLOUD_ACADEMIC_SANDBOX=False)
    def test_effective_flag_mismatch(self):
        with self.assertRaises(ValueError): self.check(PAYPAL_SANDBOX_ENABLED=False)
    def test_missing_credentials(self):
        with self.assertRaises(ValueError): self.check(PAYPAL_SANDBOX_CLIENT_SECRET='')
    def test_wrong_callback(self):
        with self.assertRaises(ValueError): self.check(PAYPAL_SANDBOX_RETURN_URL='https://example.com')
    def test_live(self):
        with self.assertRaises(ValueError): self.check(TRANSBANK_INTEGRATION_TYPE='LIVE')
    def test_insecure_cookie(self):
        with self.assertRaises(ValueError): self.check(SESSION_COOKIE_SECURE=False)
    def test_effective_live_flag(self):
        with self.assertRaises(ValueError): self.check(PAYPAL_LIVE_ENABLED=True)
    def test_effective_live_credentials(self):
        with self.assertRaises(ValueError): self.check(PAYPAL_LIVE_CLIENT_ID='fake-live')
