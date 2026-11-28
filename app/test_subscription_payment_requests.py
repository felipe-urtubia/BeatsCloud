"""Pruebas de validacion JSON comercial DDPB-62."""

import json

from dataclasses import FrozenInstanceError
from unittest.mock import PropertyMock, patch

from django.core.exceptions import RequestDataTooBig
from django.http.request import RawPostDataException
from django.test import RequestFactory, SimpleTestCase

from .subscription_payment_requests import (
    MAX_BODY_BYTES,
    MAX_JSON_DEPTH,
    MAX_SUBSCRIPTION_ID,
    PaymentRequestError,
    parse_payment_request,
)

from .subscription_quotes import QUOTE_MAX_LENGTH


class SubscriptionPaymentRequestTests(SimpleTestCase):

    databases = set()

    def setUp(self):

        self.factory = RequestFactory()

        self.valid = {
            "subscription_id": 15,
            "quote_token": "valid-token:timestamp:signature",
        }

    def request(self, raw, content_type="application/json"):

        return self.factory.generic(
            "POST",
            "/api/pago/",
            data=raw,
            content_type=content_type,
        )

    def parse(self, data):

        return parse_payment_request(
            self.request(
                json.dumps(data).encode("utf-8")
            )
        )

    def assert_error(
        self,
        code,
        request,
        status=400,
    ):

        with self.assertRaises(PaymentRequestError) as error:

            parse_payment_request(request)

        self.assertEqual(
            error.exception.code,
            code,
        )

        self.assertEqual(
            error.exception.status,
            status,
        )

    def test_empty_body_preserves_cart_checkout(self):

        request = self.request(b"", "")

        result = parse_payment_request(request)

        self.assertFalse(result.is_subscription)
        self.assertIsNone(result.subscription_id)
        self.assertIsNone(result.quote_token)

    def test_empty_json_object_preserves_cart_checkout(self):

        result = self.parse({})

        self.assertFalse(result.is_subscription)
        self.assertIsNone(result.subscription_id)

    def test_valid_subscription_request(self):

        result = self.parse(self.valid)

        self.assertTrue(result.is_subscription)
        self.assertEqual(result.subscription_id, 15)
        self.assertEqual(
            result.quote_token,
            self.valid["quote_token"],
        )

    def test_malformed_json(self):

        for raw in (
            b"{",
            b'{"subscription_id":}',
            b'{"subscription_id":15,}',
            b'{}{}',
            b"   ",
            b"\xff",
        ):

            with self.subTest(raw=raw):

                self.assert_error(
                    "invalid_json",
                    self.request(raw),
                )

    def test_non_object_json(self):

        for value in (None, [], True, False, 15, "text"):

            with self.subTest(value=value):

                self.assert_error(
                    "invalid_body",
                    self.request(
                        json.dumps(value).encode("utf-8")
                    ),
                )

    def test_duplicate_keys(self):

        cases = (
            b'{"subscription_id":15,"subscription_id":16}',
            b'{"quote_token":"one","quote_token":"two"}',
            b'{"nested":{"key":1,"key":2}}',
        )

        for raw in cases:

            with self.subTest(raw=raw):

                self.assert_error(
                    "invalid_json",
                    self.request(raw),
                )

    def test_non_finite_json_constants(self):

        for constant in ("NaN", "Infinity", "-Infinity"):

            with self.subTest(constant=constant):

                raw = (
                    '{"subscription_id":'
                    + constant
                    + '}'
                ).encode("utf-8")

                self.assert_error(
                    "invalid_json",
                    self.request(raw),
                )

    def test_unknown_or_manipulated_fields(self):

        for field in (
            "amount",
            "price",
            "amount_clp",
            "buyer_id",
            "producer_id",
            "status",
            "fulfilled_at",
            "benefits",
            "duration_count",
        ):

            with self.subTest(field=field):

                payload = {
                    **self.valid,
                    field: 100,
                }

                self.assert_error(
                    "unexpected_fields",
                    self.request(
                        json.dumps(payload).encode("utf-8")
                    ),
                )

    def test_invalid_subscription_identifiers(self):

        for value in (
            None,
            True,
            False,
            0,
            -1,
            15.0,
            15.5,
            "15",
            [],
            {},
            MAX_SUBSCRIPTION_ID + 1,
        ):

            with self.subTest(value=value):

                payload = {
                    **self.valid,
                    "subscription_id": value,
                }

                self.assert_error(
                    "invalid_subscription",
                    self.request(
                        json.dumps(payload).encode("utf-8")
                    ),
                )

    def test_missing_quote(self):

        self.assert_error(
            "quote_required",
            self.request(
                b'{"subscription_id":15}'
            ),
        )

    def test_quote_without_subscription(self):

        self.assert_error(
            "invalid_subscription",
            self.request(
                b'{"quote_token":"valid-token"}'
            ),
        )

    def test_invalid_quote_formats(self):

        for token in (
            None,
            True,
            123,
            [],
            {},
            "",
            " ",
            "token with spaces",
            "token\n",
            "token\t",
            "\u00e1",
            "A" * (QUOTE_MAX_LENGTH + 1),
        ):

            with self.subTest(value_type=type(token)):

                payload = {
                    **self.valid,
                    "quote_token": token,
                }

                self.assert_error(
                    "invalid_quote",
                    self.request(
                        json.dumps(payload).encode("utf-8")
                    ),
                )

    def test_unsupported_content_types(self):

        for content_type in (
            "text/plain",
            "text/html",
            "application/x-www-form-urlencoded",
            "application/octet-stream",
        ):

            with self.subTest(content_type=content_type):

                self.assert_error(
                    "unsupported_media_type",
                    self.request(b"{}", content_type),
                    415,
                )

    def test_json_content_type_with_charset(self):

        request = self.request(
            b"{}",
            "application/json; charset=utf-8",
        )

        self.assertFalse(
            parse_payment_request(
                request
            ).is_subscription
        )

    def test_body_size_limit(self):

        self.assert_error(
            "body_too_large",
            self.request(
                b"A" * (MAX_BODY_BYTES + 1)
            ),
            413,
        )

    def test_django_body_size_exception(self):

        request = self.request(b"{}")

        with patch.object(
            type(request),
            "body",
            new_callable=PropertyMock,
            side_effect=RequestDataTooBig,
        ):

            self.assert_error(
                "body_too_large",
                request,
                413,
            )

    def test_unavailable_request_body(self):

        request = self.request(b"{}")

        with patch.object(
            type(request),
            "body",
            new_callable=PropertyMock,
            side_effect=RawPostDataException,
        ):

            self.assert_error(
                "invalid_body",
                request,
            )

    def test_deeply_nested_json_is_rejected(self):

        raw = (
            "[" * 2000
            + "0"
            + "]" * 2000
        ).encode("utf-8")

        self.assert_error(
            "invalid_json",
            self.request(raw),
        )

    def test_identifier_boundary(self):

        payload = {
            **self.valid,
            "subscription_id": MAX_SUBSCRIPTION_ID,
        }

        result = self.parse(payload)

        self.assertEqual(
            result.subscription_id,
            MAX_SUBSCRIPTION_ID,
        )

    def test_parsed_request_is_immutable(self):

        result = self.parse(self.valid)

        with self.assertRaises(FrozenInstanceError):

            result.subscription_id = 999

    def test_deeply_nested_objects_are_rejected(self):

        raw = (
            '{"nested":' * 2000
            + "0"
            + "}" * 2000
        ).encode("utf-8")

        self.assert_error(
            "invalid_json",
            self.request(raw),
        )

    def test_explicit_depth_boundary(self):

        raw = (
            "[" * MAX_JSON_DEPTH
            + "0"
            + "]" * MAX_JSON_DEPTH
        ).encode("utf-8")

        # JSON valido, pero no es un objeto comercial.
        self.assert_error(
            "invalid_body",
            self.request(raw),
        )

        raw = (
            "[" * (MAX_JSON_DEPTH + 1)
            + "0"
            + "]" * (MAX_JSON_DEPTH + 1)
        ).encode("utf-8")

        self.assert_error(
            "invalid_json",
            self.request(raw),
        )

    def test_delimiters_inside_strings_are_ignored(self):

        value = (
            chr(34)
            + chr(92)
            + "[" * 100
            + "{" * 100
            + "}" * 100
            + "]" * 100
        )

        raw = json.dumps({
            "unexpected": value,
        }).encode("utf-8")

        # La cadena es valida. El campo no esta permitido.
        self.assert_error(
            "unexpected_fields",
            self.request(raw),
        )
