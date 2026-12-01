from django.test import SimpleTestCase
from beatcloud.paypal_live_settings import load_live_settings, LIVE_FLAGS, LIVE_FIELDS


class PayPalLiveSettingsTests(SimpleTestCase):
    def valid(self):
        return dict(PAYPAL_LIVE_ENABLED="true", PAYPAL_LIVE_CLIENT_ID="fake-live-client",
            PAYPAL_LIVE_CLIENT_SECRET="fake-live-secret", PAYPAL_LIVE_MERCHANT_ID="FAKELIVE90",
            PAYPAL_LIVE_CLP_PER_USD="1000.25", PAYPAL_LIVE_RETURN_URL="https://example.com/return",
            PAYPAL_LIVE_CANCEL_URL="https://example.com/cancel", PAYPAL_SUBSCRIPTION_FINE_CLP_PER_USD="999",
            PAYPAL_SANDBOX_CLIENT_ID="fake-sandbox-client", PAYPAL_SANDBOX_CLIENT_SECRET="fake-sandbox-secret",
            **{k: "true" for k in LIVE_FLAGS})

    def config(self, env, sandbox=False):
        return load_live_settings(env, sandbox_enabled=sandbox)

    def disabled(self, result):
        self.assertIs(result["PAYPAL_LIVE_ENABLED"], False)
        self.assertTrue(all(result[k] is False for k in LIVE_FLAGS))

    def test_default_closed(self):
        result = self.config({})
        self.disabled(result)
        self.assertFalse(result["PAYPAL_LIVE_CONFIG_READY"])
        self.assertTrue(all(result[k] == "" for k in LIVE_FIELDS))

    def test_master_required(self):
        for value in ("false", "1", "True", "yes", " true ", ""):
            env = self.valid(); env["PAYPAL_LIVE_ENABLED"] = value
            self.disabled(self.config(env))

    def test_sandbox_exclusion(self):
        for value in (True, None, "false", 0):
            self.disabled(self.config(self.valid(), value))

    def test_no_sandbox_credential_fallback(self):
        for key in LIVE_FIELDS:
            env = self.valid(); del env[key]
            self.disabled(self.config(env))
        for kind in ("CLIENT_ID", "CLIENT_SECRET"):
            env = self.valid(); env["PAYPAL_LIVE_"+kind] = env["PAYPAL_SANDBOX_"+kind]
            self.disabled(self.config(env))

    def test_invalid_rate(self):
        for rate in ("NaN", "Infinity", "0", "100000.01", "1e3", "1.0000001", " 1000"):
            env = self.valid(); env["PAYPAL_LIVE_CLP_PER_USD"] = rate
            self.disabled(self.config(env))

    def test_invalid_callback_or_merchant(self):
        for url in ("http://example.com/return", "https://user@example.com/a", "https://example.com/a#x",
                    "https://example.com:444/a", "https://example.com/a?token=x", "https://example.com:bad/a"):
            env = self.valid(); env["PAYPAL_LIVE_RETURN_URL"] = url
            self.disabled(self.config(env))
        env = self.valid(); env["PAYPAL_LIVE_CANCEL_URL"] = env["PAYPAL_LIVE_RETURN_URL"]
        self.disabled(self.config(env))
        env = self.valid(); env["PAYPAL_LIVE_MERCHANT_ID"] = "wrong/id"
        self.disabled(self.config(env))

    def test_flags_independent_and_explicit(self):
        env = self.valid(); result = self.config(env)
        self.assertIs(result["PAYPAL_LIVE_ENABLED"], True)
        self.assertTrue(all(result[k] is True for k in LIVE_FLAGS))
        for key in LIVE_FLAGS:
            env = self.valid(); env[key] = "1"
            self.assertIs(self.config(env)[key], False)

    def test_fine_rate_separate(self):
        env = self.valid(); env["PAYPAL_SUBSCRIPTION_FINE_CLP_PER_USD"] = ""
        result = self.config(env)
        self.assertIs(result["PAYPAL_LIVE_ENABLED"], True)
        self.assertEqual(result["PAYPAL_SUBSCRIPTION_FINE_CLP_PER_USD"], "")
        for key in ("PAYPAL_SUBSCRIPTION_FINE_QUOTE_ENABLED", "PAYPAL_SUBSCRIPTION_FINE_ORDER_ENABLED",
                    "PAYPAL_SUBSCRIPTION_FINE_CAPTURE_ENABLED", "PAYPAL_LIVE_FINE_ADAPTER_ENABLED"):
            self.assertIs(result[key], False)
        self.assertEqual(result["PAYPAL_LIVE_CLP_PER_USD"], "1000.25")
