from decimal import Decimal
from types import SimpleNamespace
from datetime import timedelta

from django.test import SimpleTestCase
from django.utils import timezone

from .webpay_reconciliation import (
    _response_code,
    _is_authorized,
    _can_mark_cancelled,
)


class WebpayOBS21StrictTests(SimpleTestCase):

    INVALID_CODES = (
        False, True, 0.0, 0.5, -0.5,
        "0", "-2", "", [], {},
        Decimal("0"), float("inf"), float("nan"),
    )

    def test_integer_zero_is_authorized(self):
        self.assertTrue(_is_authorized({
            "status": "AUTHORIZED",
            "response_code": 0,
        }))

    def test_invalid_codes_are_rejected(self):
        for code in self.INVALID_CODES:
            with self.subTest(code=repr(code)):
                response = {
                    "status": "AUTHORIZED",
                    "response_code": code,
                }
                self.assertIsNone(_response_code(response))
                self.assertFalse(_is_authorized(response))

    def test_missing_code_is_not_authorized(self):
        self.assertFalse(_is_authorized({
            "status": "AUTHORIZED",
        }))

        self.assertFalse(_is_authorized({
            "status": "AUTHORIZED",
            "response_code": None,
        }))

    def test_sdk_object_response(self):
        self.assertTrue(_is_authorized(
            SimpleNamespace(
                status="AUTHORIZED",
                response_code=0,
            )
        ))

        self.assertFalse(_is_authorized(
            SimpleNamespace(
                status="AUTHORIZED",
                response_code=False,
            )
        ))

    def test_invalid_codes_cannot_cancel_payment(self):
        now = timezone.now()
        order = SimpleNamespace(
            timestamp=now - timedelta(hours=1)
        )

        for status in (
            "FAILED", "INITIALIZED",
            "REVERSED", "NULLIFIED",
        ):
            for code in self.INVALID_CODES:
                with self.subTest(
                    status=status, code=repr(code)
                ):
                    self.assertFalse(_can_mark_cancelled(
                        order,
                        {
                            "status": status,
                            "response_code": code,
                        },
                        "timeout",
                        now,
                    ))

    def test_valid_cancellation_preserved(self):
        now = timezone.now()
        order = SimpleNamespace(
            timestamp=now - timedelta(hours=1)
        )

        for status, code in (
            ("FAILED", -1),
            ("INITIALIZED", -2),
            ("INITIALIZED", None),
        ):
            with self.subTest(status=status, code=code):
                self.assertTrue(_can_mark_cancelled(
                    order,
                    {
                        "status": status,
                        "response_code": code,
                    },
                    "timeout",
                    now,
                ))
