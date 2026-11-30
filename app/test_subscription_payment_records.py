"""Pruebas de persistencia comercial de DDPB-62."""

from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

from django.test import SimpleTestCase

from .models import WebpayTransaction
from .subscription_payment_records import (
    contract_snapshot,
    contract_period,
)


UTC = timezone.utc


class SubscriptionPaymentRecordsTests(SimpleTestCase):

    databases = set()

    def setUp(self):

        # These date/snapshot unit tests have no persisted payment.
        # Real refund queries remain covered by RefundedMembershipTests.
        refund_lookup = patch(
            "app.subscription_payment_records.is_subscription_refunded",
            return_value=False,
        )
        self.refund_lookup = refund_lookup.start()
        self.addCleanup(refund_lookup.stop)

        self.start = datetime(
            2026, 1, 31, 12, tzinfo=UTC
        )

        self.now = datetime(
            2026, 2, 10, 12, tzinfo=UTC
        )

        self.original = {
            "detalle": "Plan Premium",
            "descripcion": "Produccion musical",
            "beneficios": ["Mezcla", "Composicion"],
            "precio": 20000,
        }

        self.payment = SimpleNamespace(
            suscripcion_id=1,
            suscripcion_snapshot=self.original,
            amount=Decimal("20000.00"),
            status=WebpayTransaction.ESTADO_AUTORIZADO,
            archived_for_review=False,
            fulfilled_at=self.start,
            suscripcion_duracion_cantidad=1,
            suscripcion_duracion_unidad="meses",
        )

    def test_original_snapshot(self):

        result = contract_snapshot(self.payment)

        self.assertEqual(result, self.original)
        self.assertIsNot(result, self.original)

    def test_snapshot_is_independent(self):

        result = contract_snapshot(self.payment)
        result["beneficios"].append("Extra")

        self.assertEqual(
            self.original["beneficios"],
            ["Mezcla", "Composicion"],
        )

    def test_missing_or_invalid_snapshot(self):

        for value in ({}, None, [], "invalid"):

            with self.subTest(value=value):

                self.payment.suscripcion_snapshot = value

                self.assertIsNone(
                    contract_snapshot(self.payment)
                )

    def test_incomplete_snapshot(self):

        for key in self.original:

            with self.subTest(key=key):

                snapshot = dict(self.original)
                del snapshot[key]

                self.payment.suscripcion_snapshot = snapshot

                self.assertIsNone(
                    contract_snapshot(self.payment)
                )

    def test_invalid_snapshot_price(self):

        for price in (
            True,
            False,
            0,
            -1,
            20000.5,
            "20000",
            None,
        ):

            with self.subTest(price=price):

                self.payment.suscripcion_snapshot = {
                    **self.original,
                    "precio": price,
                }

                self.assertIsNone(
                    contract_snapshot(self.payment)
                )

    def test_invalid_snapshot_text(self):

        cases = (
            ("detalle", ""),
            ("detalle", "   "),
            ("detalle", 123),
            ("descripcion", None),
            ("descripcion", []),
        )

        for field, value in cases:

            with self.subTest(field=field, value=value):

                self.payment.suscripcion_snapshot = {
                    **self.original,
                    field: value,
                }

                self.assertIsNone(
                    contract_snapshot(self.payment)
                )

    def test_invalid_benefits(self):

        for benefits in (
            "Mezcla",
            None,
            {},
            ["Mezcla", 123],
            ["Mezcla", False],
        ):

            with self.subTest(benefits=benefits):

                self.payment.suscripcion_snapshot = {
                    **self.original,
                    "beneficios": benefits,
                }

                self.assertIsNone(
                    contract_snapshot(self.payment)
                )

    def test_extra_snapshot_fields_are_excluded(self):

        self.payment.suscripcion_snapshot = {
            **self.original,
            "internal_secret": "SIMULATED",
            "webpay_token": "SIMULATED",
        }

        self.assertEqual(
            contract_snapshot(self.payment),
            self.original,
        )

    def test_invalid_or_inconsistent_amount(self):

        for amount in (
            Decimal("25000.00"),
            Decimal("20000.01"),
            Decimal("0"),
            Decimal("-1"),
            Decimal("NaN"),
            Decimal("Infinity"),
            Decimal("-Infinity"),
            None,
            "invalid",
        ):

            with self.subTest(amount=amount):

                self.payment.amount = amount

                self.assertIsNone(
                    contract_snapshot(self.payment)
                )

    def test_active_monthly_contract(self):

        period = contract_period(
            self.payment,
            self.now,
        )

        self.assertIsNotNone(period)
        self.assertTrue(period["active"])

        self.assertEqual(
            period["starts_at"],
            self.start,
        )

        self.assertEqual(
            period["expires_at"],
            datetime(2026, 2, 28, 12, tzinfo=UTC),
        )

        self.assertEqual(period["duration_count"], 1)
        self.assertEqual(period["duration_unit"], "meses")

    def test_exact_expiration(self):

        period = contract_period(
            self.payment,
            datetime(2026, 2, 28, 12, tzinfo=UTC),
        )

        self.assertIsNotNone(period)
        self.assertFalse(period["active"])

    def test_non_authorized_payments(self):

        for status in (
            WebpayTransaction.ESTADO_PENDIENTE,
            WebpayTransaction.ESTADO_CANCELADO,
            "INVALID",
        ):

            with self.subTest(status=status):

                self.payment.status = status

                self.assertIsNone(
                    contract_period(
                        self.payment,
                        self.now,
                    )
                )

    def test_authorized_without_delivery(self):

        self.payment.fulfilled_at = None

        self.assertIsNone(
            contract_period(self.payment, self.now)
        )

    def test_archived_payment(self):

        self.payment.archived_for_review = True

        self.assertIsNone(
            contract_period(self.payment, self.now)
        )

    def test_track_payment_excluded(self):

        self.payment.suscripcion_id = None

        self.assertIsNone(
            contract_period(self.payment, self.now)
        )

    def test_invalid_delivery_dates(self):

        for starts_at in (
            datetime(2026, 3, 1, 12, tzinfo=UTC),
            datetime(2026, 1, 31, 12),
            "2026-01-31",
            123,
        ):

            with self.subTest(starts_at=starts_at):

                self.payment.fulfilled_at = starts_at

                self.assertIsNone(
                    contract_period(
                        self.payment,
                        self.now,
                    )
                )

    def test_invalid_reference_date(self):

        for reference in (
            datetime(2026, 2, 10, 12),
            "2026-02-10",
            123,
        ):

            with self.subTest(reference=reference):

                self.assertIsNone(
                    contract_period(
                        self.payment,
                        reference,
                    )
                )

    def test_legacy_thirty_day_contract(self):

        self.payment.suscripcion_duracion_cantidad = 30
        self.payment.suscripcion_duracion_unidad = "dias"

        period = contract_period(
            self.payment,
            self.now,
        )

        self.assertIsNotNone(period)

        self.assertEqual(
            period["expires_at"],
            datetime(2026, 3, 2, 12, tzinfo=UTC),
        )

    def test_invalid_contract_duration(self):

        cases = (
            (0, "meses"),
            (-1, "meses"),
            (13, "meses"),
            (6, "anios"),
            (True, "meses"),
            (1.5, "meses"),
            (1, "invalid"),
            (29, "dias"),
        )

        for quantity, unit in cases:

            with self.subTest(quantity=quantity, unit=unit):

                self.payment.suscripcion_duracion_cantidad = quantity
                self.payment.suscripcion_duracion_unidad = unit

                self.assertIsNone(
                    contract_period(
                        self.payment,
                        self.now,
                    )
                )

    def test_annual_leap_year_contract(self):

        self.payment.fulfilled_at = datetime(
            2024, 2, 29, 12, tzinfo=UTC
        )

        self.payment.suscripcion_duracion_unidad = "anios"

        for quantity, year in ((1, 2025), (2, 2026)):

            with self.subTest(quantity=quantity):

                self.payment.suscripcion_duracion_cantidad = quantity

                period = contract_period(
                    self.payment,
                    datetime(2024, 3, 15, 12, tzinfo=UTC),
                )

                self.assertIsNotNone(period)

                self.assertEqual(
                    period["expires_at"],
                    datetime(year, 2, 28, 12, tzinfo=UTC),
                )

    def test_modified_or_disabled_plan(self):

        self.payment.suscripcion = SimpleNamespace(
            precio=50000,
            activo=False,
            detalle="Plan modificado",
            beneficios=["Nuevos beneficios"],
        )

        snapshot = contract_snapshot(self.payment)

        self.assertEqual(snapshot, self.original)

        period = contract_period(
            self.payment,
            self.now,
        )

        self.assertIsNotNone(period)
        self.assertTrue(period["active"])

    def test_missing_snapshot_preserves_period(self):

        self.payment.suscripcion_snapshot = {}

        self.assertIsNone(
            contract_snapshot(self.payment)
        )

        period = contract_period(
            self.payment,
            self.now,
        )

        self.assertIsNotNone(period)
        self.assertTrue(period["active"])

    def test_confirmed_refund_preserves_dates_but_revokes_access(self):

        self.refund_lookup.return_value = True
        period = contract_period(self.payment, self.now)

        self.refund_lookup.assert_called_once_with(self.payment, self.now)
        self.assertIsNotNone(period)
        self.assertTrue(period["refunded"])
        self.assertFalse(period["active"])
        self.assertEqual(period["starts_at"], self.start)
        self.assertEqual(
            period["expires_at"],
            datetime(2026, 2, 28, 12, tzinfo=UTC),
        )
