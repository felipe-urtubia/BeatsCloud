from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase

from beatcloud.commercial_config import load_penalty_policy


PREFIX = "SUBSCRIPTION_PENALTY_POLICY_"

VALID = {
    PREFIX + "ENABLED": "true",
    PREFIX + "VERSION": "fixture-v1",
    PREFIX + "TEXT": "Fictional contractual terms for testing only.",
    PREFIX + "FINE_CLP": "1000",
}


class CommercialConfigTests(SimpleTestCase):
    def test_disabled_by_default(self):
        self.assertIsNone(load_penalty_policy({}))

    def test_explicitly_disabled(self):
        self.assertIsNone(load_penalty_policy({
            **VALID,
            PREFIX + "ENABLED": "false",
        }))

    def test_invalid_activation_flag(self):
        for value in ("yes", "1", "", "invalid"):
            with self.subTest(value=value):
                with self.assertRaises(ImproperlyConfigured):
                    load_penalty_policy({
                        PREFIX + "ENABLED": value,
                    })

    def test_enabled_requires_all_fields(self):
        for name in ("VERSION", "TEXT", "FINE_CLP"):
            data = VALID.copy()
            data.pop(PREFIX + name)

            with self.subTest(name=name):
                with self.assertRaises(ImproperlyConfigured):
                    load_penalty_policy(data)

    def test_valid_policy(self):
        self.assertEqual(load_penalty_policy(VALID), {
            "version": "fixture-v1",
            "text": VALID[PREFIX + "TEXT"],
            "fine_amount_clp": 1000,
        })

    def test_invalid_version(self):
        for value in ("", "bad version", "x" * 81):
            with self.subTest(value=value):
                with self.assertRaises(ImproperlyConfigured):
                    load_penalty_policy({
                        **VALID,
                        PREFIX + "VERSION": value,
                    })

    def test_invalid_text(self):
        for value in ("short", "x" * 10001, "x" * 30 + chr(0)):
            with self.subTest(length=len(value)):
                with self.assertRaises(ImproperlyConfigured):
                    load_penalty_policy({
                        **VALID,
                        PREFIX + "TEXT": value,
                    })

    def test_invalid_amount(self):
        for value in ("0", "-1", "1.5", "true", "100000000"):
            with self.subTest(value=value):
                with self.assertRaises(ImproperlyConfigured):
                    load_penalty_policy({
                        **VALID,
                        PREFIX + "FINE_CLP": value,
                    })

    def test_amount_boundaries(self):
        for value in ("1", "99999999"):
            with self.subTest(value=value):
                policy = load_penalty_policy({
                    **VALID,
                    PREFIX + "FINE_CLP": value,
                })
                self.assertEqual(
                    policy["fine_amount_clp"],
                    int(value),
                )

    def test_configuration_does_not_modify_input(self):
        data = VALID.copy()
        load_penalty_policy(data)
        self.assertEqual(data, VALID)
