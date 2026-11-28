"""Pruebas unitarias de cotizaciones DDPB-62."""

from types import SimpleNamespace
from unittest.mock import patch

from django.core import signing
from django.test import SimpleTestCase

from .subscription_quotes import (
    QUOTE_SALT,
    QUOTE_MAX_AGE,
    QUOTE_MAX_LENGTH,
    QuoteError,
    build_quote_terms,
    create_quote,
    verify_quote,
)


class SubscriptionQuotesTests(SimpleTestCase):

    databases = set()

    def setUp(self):

        self.buyer_id = 10

        self.plan = SimpleNamespace(
            pk=30,
            user_id=40,
            user=SimpleNamespace(user_id=50),
            detalle="Plan Premium",
            descripcion="Produccion musical",
            beneficios=["Mezcla", "Composicion"],
            precio=15000,
            activo=True,
            duracion_cantidad=1,
            duracion_unidad="meses",
        )

    def quote(self):
        return create_quote(self.buyer_id, self.plan)

    def token(self):
        return self.quote()["quote_token"]

    def assert_error(self, code, callback, *args):

        with self.assertRaises(QuoteError) as error:
            callback(*args)

        self.assertEqual(error.exception.code, code)

    def test_valid_signed_quote(self):

        quote = self.quote()

        self.assertEqual(quote["amount_clp"], 15000)
        self.assertEqual(quote["currency"], "CLP")
        self.assertEqual(quote["buyer_id"], 10)
        self.assertEqual(quote["subscription_id"], 30)
        self.assertEqual(quote["producer_id"], 40)
        self.assertEqual(quote["producer_user_id"], 50)
        self.assertEqual(quote["expires_in"], 600)

        result = verify_quote(
            quote["quote_token"],
            self.buyer_id,
            self.plan,
        )

        self.assertEqual(
            result,
            build_quote_terms(self.buyer_id, self.plan),
        )

    def test_tampered_signature(self):

        token = self.token()

        replacement = "A" if token[-1] != "A" else "B"

        modified = token[:-1] + replacement

        self.assert_error(
            "invalid_quote",
            verify_quote,
            modified,
            self.buyer_id,
            self.plan,
        )

    def test_expired_quote(self):

        with patch(
            "django.core.signing.time.time",
            return_value=1000000,
        ):
            token = self.token()

        with patch(
            "django.core.signing.time.time",
            return_value=1000000 + QUOTE_MAX_AGE + 1,
        ):
            self.assert_error(
                "expired_quote",
                verify_quote,
                token,
                self.buyer_id,
                self.plan,
            )

    def test_quote_inside_validity_window(self):

        with patch(
            "django.core.signing.time.time",
            return_value=1000000,
        ):
            token = self.token()

        with patch(
            "django.core.signing.time.time",
            return_value=1000000 + QUOTE_MAX_AGE - 1,
        ):
            result = verify_quote(
                token,
                self.buyer_id,
                self.plan,
            )

        self.assertEqual(result["amount_clp"], 15000)

    def test_wrong_signing_salt(self):

        token = signing.dumps(
            build_quote_terms(self.buyer_id, self.plan),
            salt="beatscloud.unrelated",
        )

        self.assert_error(
            "invalid_quote",
            verify_quote,
            token,
            self.buyer_id,
            self.plan,
        )

    def test_other_buyer(self):

        self.assert_error(
            "invalid_quote",
            verify_quote,
            self.token(),
            99,
            self.plan,
        )

    def test_other_subscription(self):

        token = self.token()

        self.plan.pk = 31

        self.assert_error(
            "invalid_quote",
            verify_quote,
            token,
            self.buyer_id,
            self.plan,
        )

    def test_changed_commercial_conditions(self):

        cases = (
            ("precio", 25000),
            ("detalle", "Nuevo plan"),
            ("descripcion", "Nuevas condiciones"),
            ("beneficios", ["Masterizacion"]),
            ("duracion_cantidad", 2),
            ("duracion_unidad", "anios"),
            ("user_id", 41),
        )

        for field, value in cases:

            with self.subTest(field=field):

                original = getattr(self.plan, field)
                token = self.token()

                try:

                    setattr(self.plan, field, value)

                    self.assert_error(
                        "quote_changed",
                        verify_quote,
                        token,
                        self.buyer_id,
                        self.plan,
                    )

                finally:

                    setattr(self.plan, field, original)

    def test_changed_producer_account(self):

        token = self.token()

        self.plan.user.user_id = 51

        self.assert_error(
            "quote_changed",
            verify_quote,
            token,
            self.buyer_id,
            self.plan,
        )

    def test_disabled_plan(self):

        token = self.token()

        self.plan.activo = False

        self.assert_error(
            "plan_unavailable",
            verify_quote,
            token,
            self.buyer_id,
            self.plan,
        )

        self.assert_error(
            "plan_unavailable",
            create_quote,
            self.buyer_id,
            self.plan,
        )

    def test_invalid_plan_price(self):

        for value in (
            True,
            0,
            -1,
            15000.5,
            "15000",
            100000000,
        ):

            with self.subTest(value=value):

                self.plan.precio = value

                self.assert_error(
                    "invalid_plan",
                    create_quote,
                    self.buyer_id,
                    self.plan,
                )

    def test_invalid_plan_duration(self):

        for value in (0, -1, 13, True, 1.5):

            with self.subTest(value=value):

                self.plan.duracion_cantidad = value

                self.assert_error(
                    "invalid_plan",
                    create_quote,
                    self.buyer_id,
                    self.plan,
                )

    def test_invalid_buyer(self):

        for value in (None, False, True, 0, -1, "10"):

            with self.subTest(value=value):

                self.assert_error(
                    "invalid_buyer",
                    create_quote,
                    value,
                    self.plan,
                )

    def test_own_subscription(self):

        self.assert_error(
            "own_plan",
            create_quote,
            self.plan.user.user_id,
            self.plan,
        )

    def test_invalid_token_input(self):

        for value in (
            None,
            True,
            123,
            [],
            "",
            "invalid",
            "A" * (QUOTE_MAX_LENGTH + 1),
        ):

            with self.subTest(value_type=type(value)):

                self.assert_error(
                    "invalid_quote",
                    verify_quote,
                    value,
                    self.buyer_id,
                    self.plan,
                )

    def test_invalid_signed_payload(self):

        for value in (None, [], {}, "invalid"):

            with self.subTest(value=value):

                token = signing.dumps(
                    value,
                    salt=QUOTE_SALT,
                )

                self.assert_error(
                    "invalid_quote",
                    verify_quote,
                    token,
                    self.buyer_id,
                    self.plan,
                )

    def test_unexpected_signed_fields(self):

        terms = build_quote_terms(
            self.buyer_id,
            self.plan,
        )

        terms["unexpected"] = True

        token = signing.dumps(
            terms,
            salt=QUOTE_SALT,
        )

        self.assert_error(
            "quote_changed",
            verify_quote,
            token,
            self.buyer_id,
            self.plan,
        )

    def test_signed_type_manipulation(self):

        terms = build_quote_terms(
            self.buyer_id,
            self.plan,
        )

        terms["duration_count"] = True

        token = signing.dumps(
            terms,
            salt=QUOTE_SALT,
        )

        self.assert_error(
            "quote_changed",
            verify_quote,
            token,
            self.buyer_id,
            self.plan,
        )

    def test_quote_does_not_modify_plan(self):

        quote = self.quote()

        quote["benefits"].append("Beneficio ficticio")

        self.assertEqual(
            self.plan.beneficios,
            ["Mezcla", "Composicion"],
        )

        verified = verify_quote(
            quote["quote_token"],
            self.buyer_id,
            self.plan,
        )

        self.assertEqual(
            verified["benefits"],
            ["Mezcla", "Composicion"],
        )

    def test_quote_does_not_include_provider_credentials(self):

        quote = self.quote()

        payload = signing.loads(
            quote["quote_token"],
            salt=QUOTE_SALT,
        )

        self.assertEqual(
            set(payload),
            {
                "version",
                "buyer_id",
                "subscription_id",
                "producer_id",
                "producer_user_id",
                "title",
                "description",
                "benefits",
                "amount_clp",
                "currency",
                "duration_count",
                "duration_unit",
            },
        )
