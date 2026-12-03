import unittest

from .subscription_plans import MAX_PLAN_PRICE, validate_subscription_plan


class SubscriptionPlanPriceTests(unittest.TestCase):
    def test_inclusive_bounds_and_typical_prices(self):
        self.assertEqual(MAX_PLAN_PRICE, 250000)
        for value in (1, 45000, 249999, 250000, "1", "250000"):
            with self.subTest(value=value):
                self.assertEqual(validate_subscription_plan({"detalle": "Plan", "precio": value})["precio"], int(value))
                self.assertEqual(validate_subscription_plan({"precio": value}, partial=True)["precio"], int(value))

    def test_invalid_prices_create_and_edit(self):
        for value in (None, "", 0, -1, 250001, 99999999, 1.5, 250000.0, True, False, "250001", "-1", "1.5", "2.5e5", "250.000", " 1", "1\n", "١", [], {}):
            with self.subTest(value=value):
                with self.assertRaisesRegex(ValueError, r"250\.000 CLP"):
                    validate_subscription_plan({"detalle": "Plan", "precio": value})
                with self.assertRaisesRegex(ValueError, r"250\.000 CLP"):
                    validate_subscription_plan({"precio": value}, partial=True)

    def test_price_required_on_create(self):
        with self.assertRaises(ValueError):
            validate_subscription_plan({"detalle": "Plan"})

    def test_partial_update_does_not_replace_price(self):
        self.assertEqual(validate_subscription_plan({"activo": False}, partial=True), {"activo": False})
