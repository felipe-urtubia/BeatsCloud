"""Concurrent Sandbox completion and evidence protection."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event

from django.contrib.auth.models import User
from django.db import (
    IntegrityError,
    close_old_connections,
    connections,
    transaction,
)
from django.test import TransactionTestCase, override_settings
from django.utils import timezone

from .models import (
    HistorialCompra,
    HistorialVenta,
    Licencia,
    PaymentAttempt,
    PaymentOrder,
    Usuario,
    WebpayTransaction,
)
from .payment_orders import PaymentOrderError
from .paypal_sandbox_completion import complete_sandbox_order


@override_settings(DEBUG=True, PAYPAL_SANDBOX_ENABLED=True)
class SandboxCompletionConcurrencyTests(TransactionTestCase):

    def setUp(self):

        self.buyer = User.objects.create_user(
            username="ddpb90-concurrency-buyer"
        )

        Usuario.objects.create(
            user=self.buyer,
            tipo_usu=Usuario.ARTISTA,
        )

        self.order = PaymentOrder.objects.create(
            buyer=self.buyer,
            kind="CART",
            amount_clp=1190,
            currency="CLP",
            status="REVIEW_REQUIRED",
            cart_snapshot=[{
                "venta_id": 1,
                "track_id": 1,
                "precio": 1000,
                "iva": 190,
            }],
        )

        self._attempt = None

    def close_order(self):
        return complete_sandbox_order(
            buyer_id=self.buyer.pk,
            attempt_id=self.attempt.public_id,
        )

    @staticmethod
    def worker(operation):

        close_old_connections()

        try:
            with connections["default"].cursor() as cursor:
                cursor.execute(
                    "SET lock_timeout = '8s'"
                )
                cursor.execute(
                    "SET statement_timeout = '15s'"
                )

            return operation()

        finally:
            connections.close_all()

    def assert_no_delivery(self):

        self.assertFalse(HistorialCompra.objects.exists())
        self.assertFalse(HistorialVenta.objects.exists())
        self.assertFalse(Licencia.objects.exists())
        self.assertFalse(WebpayTransaction.objects.exists())

    def test_two_simultaneous_completions(self):
        self._attempt = self.make_attempt()

        barrier = Barrier(2)

        def operation():
            barrier.wait(timeout=5)
            return self.close_order()

        with ThreadPoolExecutor(max_workers=2) as pool:

            first = pool.submit(
                self.worker, operation
            )

            second = pool.submit(
                self.worker, operation
            )

            result1 = first.result(timeout=25)
            result2 = second.result(timeout=25)

        self.assertEqual(result1, result2)

        self.order.refresh_from_db()
        self.attempt.refresh_from_db()

        self.assertEqual(
            self.order.status, "TEST_COMPLETED"
        )

        self.assertEqual(
            self.order.sandbox_completed_attempt_id,
            self.attempt.pk,
        )

        self.assertEqual(
            PaymentAttempt.objects.filter(
                order=self.order
            ).count(),
            1,
        )

        self.assertFalse(result1["fulfilled"])
        self.assert_no_delivery()

    def test_capture_mutation_during_completion(self):
        self._attempt = self.make_attempt()

        started = Event()

        def mutate():

            started.set()

            try:
                PaymentAttempt.objects.filter(
                    pk=self.attempt.pk
                ).update(
                    capture_reference="ALTEREDCAPTURE90"
                )

            except IntegrityError:
                return "REJECTED"

            return "MODIFIED"

        with ThreadPoolExecutor(max_workers=1) as pool:

            with transaction.atomic():

                result = self.close_order()

                future = pool.submit(
                    self.worker, mutate
                )

                self.assertTrue(
                    started.wait(timeout=5)
                )

            outcome = future.result(timeout=25)

        self.assertEqual(outcome, "REJECTED")

        self.order.refresh_from_db()
        self.attempt.refresh_from_db()

        self.assertEqual(
            self.order.status, "TEST_COMPLETED"
        )

        self.assertEqual(
            self.attempt.capture_reference,
            "CONCURRENTCAPTURE90",
        )

        self.assertFalse(result["fulfilled"])
        self.assert_no_delivery()

    def test_completion_rechecks_capture_after_lock(self):

        self._attempt = self.make_attempt("PENDING")
        started = Event()

        def complete():
            started.set()
            return self.close_order()

        with ThreadPoolExecutor(max_workers=1) as pool:

            with transaction.atomic():

                PaymentAttempt.objects.select_for_update().get(
                    pk=self.attempt.pk
                )

                future = pool.submit(
                    self.worker, complete
                )

                self.assertTrue(started.wait(timeout=5))

                PaymentAttempt.objects.filter(
                    pk=self.attempt.pk
                ).update(
                    status="CAPTURED",
                    capture_reference="CONCURRENTCAPTURE90",
                    capture_verified_at=timezone.now(),
                )

            result = future.result(timeout=25)

        self.order.refresh_from_db()
        self.attempt.refresh_from_db()

        self.assertEqual(
            self.order.status, "TEST_COMPLETED"
        )
        self.assertEqual(self.attempt.status, "CAPTURED")
        self.assertFalse(result["fulfilled"])
        self.assert_no_delivery()


    def make_attempt(self, status='CAPTURED'):
        return PaymentAttempt.objects.create(order=self.order, provider='PAYPAL', environment='TEST', merchant_fingerprint='a' * 64, currency='USD', amount_minor=119, provider_reference='CONCURRENTORDER90', capture_reference=('CONCURRENTCAPTURE90' if status == 'CAPTURED' else None), capture_verified_at=(timezone.now() if status == 'CAPTURED' else None), status=status)

    @property
    def attempt(self):
        if self._attempt is None:
            self._attempt = self.make_attempt()
        return self._attempt
