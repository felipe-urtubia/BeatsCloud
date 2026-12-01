"""Concurrency of cart delivery, with synthetic captures in isolated PostgreSQL."""
from concurrent.futures import ThreadPoolExecutor
from queue import Queue
from time import monotonic, sleep

from django.db import connection, connections, close_old_connections, transaction
from django.test import TransactionTestCase, override_settings

from . import test_paypal_cart_fulfillment as fixtures
from .models import HistorialCompra, HistorialVenta, Licencia, Venta, WebpayTransaction
from .payment_orders import PaymentOrderError
from .license_service import verify_license


class RollbackDelivery(Exception):
    pass


@override_settings(
    PAYPAL_COMMERCIAL_FULFILLMENT_ENABLED=True,
    LICENSE_SIGNING_KEY="ddpb90-cart-concurrency-fixture-key-2026",
    LICENSE_SIGNING_KEY_FALLBACKS=(),
)
class PayPalCartFulfillmentConcurrencyTests(TransactionTestCase):
    setUp = fixtures.PayPalCartFulfillmentTests.setUp
    capture = fixtures.PayPalCartFulfillmentTests.capture
    fulfill = fixtures.PayPalCartFulfillmentTests.fulfill
    assert_pending_delivery = fixtures.PayPalCartFulfillmentTests.assert_pending_delivery

    @staticmethod
    def worker(operation, pids):
        close_old_connections()
        try:
            with connections["default"].cursor() as cursor:
                cursor.execute("SET lock_timeout = '15s'")
                cursor.execute("SET statement_timeout = '25s'")
                cursor.execute("SELECT pg_backend_pid()")
                pids.put(cursor.fetchone()[0])
            return operation()
        finally:
            connections.close_all()

    def assert_blocked_by_current_transaction(self, pids, future):
        pid = pids.get(timeout=8)
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_backend_pid()")
            owner = cursor.fetchone()[0]
        self.assertNotEqual(pid, owner)
        deadline = monotonic() + 6
        while monotonic() < deadline:
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_blocking_pids(%s)", [pid])
                blockers = cursor.fetchone()[0]
            if owner in blockers:
                return
            if future.done():
                future.result()
                self.fail("Second operation completed before lock release.")
            sleep(0.05)
        self.fail("PostgreSQL did not confirm expected blocking.")

    def assert_delivered_once(self, attempt):
        self.order.refresh_from_db()
        attempt.refresh_from_db()
        self.assertEqual(self.order.status, "FULFILLED")
        self.assertEqual(self.order.commercial_fulfilled_attempt_id, attempt.pk)
        self.assertEqual(attempt.status, "CAPTURED")
        self.assertEqual(HistorialCompra.objects.count(), 2)
        self.assertEqual(HistorialVenta.objects.count(), 2)
        self.assertEqual(Licencia.objects.count(), 2)
        self.assertEqual(HistorialCompra.objects.filter(payment_attempt=attempt).count(), 2)
        self.assertEqual(HistorialVenta.objects.filter(payment_attempt=attempt).count(), 2)
        self.assertEqual(Licencia.objects.filter(payment_attempt=attempt).count(), 2)
        self.assertTrue(all(verify_license(row) for row in Licencia.objects.all()))
        self.assertFalse(Venta.objects.exists())
        self.assertFalse(WebpayTransaction.objects.exists())

    def test_simultaneous_delivery_returns_same_result(self):
        attempt = self.capture()
        pids = Queue()
        with ThreadPoolExecutor(max_workers=1) as pool:
            with transaction.atomic():
                first = self.fulfill(attempt)
                future = pool.submit(self.worker, lambda: self.fulfill(attempt), pids)
                self.assert_blocked_by_current_transaction(pids, future)
            second = future.result(timeout=30)
        self.assertEqual(first, second)
        self.assert_delivered_once(attempt)

    def test_waiting_delivery_recovers_after_first_transaction_rollback(self):
        attempt = self.capture()
        pids = Queue()
        with ThreadPoolExecutor(max_workers=1) as pool:
            with self.assertRaises(RollbackDelivery):
                with transaction.atomic():
                    first = self.fulfill(attempt)
                    self.assertTrue(first["fulfilled"])
                    discarded_ids = list(Licencia.objects.values_list("pk", flat=True))
                    future = pool.submit(self.worker, lambda: self.fulfill(attempt), pids)
                    self.assert_blocked_by_current_transaction(pids, future)
                    raise RollbackDelivery()
            second = future.result(timeout=30)
        self.assertTrue(second["fulfilled"])
        self.assertFalse(Licencia.objects.filter(pk__in=discarded_ids).exists())
        self.assert_delivered_once(attempt)

    def test_delivery_rechecks_cart_after_concurrent_edit(self):
        attempt = self.capture()
        pids = Queue()
        def deliver():
            try:
                self.fulfill(attempt)
            except PaymentOrderError:
                return "REJECTED"
            return "DELIVERED"

        with ThreadPoolExecutor(max_workers=1) as pool:
            with transaction.atomic():
                row = Venta.objects.select_for_update().get(pk=self.sales[0].pk)
                future = pool.submit(self.worker, deliver, pids)
                self.assert_blocked_by_current_transaction(pids, future)
                Venta.objects.filter(pk=row.pk).update(precio=9999, precio_total=10189)
            result = future.result(timeout=30)
        self.assertEqual(result, "REJECTED")
        self.assert_pending_delivery(attempt)
        self.assertFalse(HistorialCompra.objects.exists())
        self.assertFalse(HistorialVenta.objects.exists())
        self.assertFalse(WebpayTransaction.objects.exists())
        self.assertEqual(Venta.objects.get(pk=self.sales[0].pk).precio, 9999)
