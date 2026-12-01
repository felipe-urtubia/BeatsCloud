from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase

from .models import PaymentOrder, Suscripcion, Usuario, WebpayTransaction


class PaymentOrderTests(TestCase):
    def setUp(self):
        self.buyer = User.objects.create_user(username="ddpb90-buyer")
        self.other = User.objects.create_user(username="ddpb90-other")
        producer = Usuario.objects.create(user=User.objects.create_user(username="ddpb90-producer"), tipo_usu=Usuario.PRODUCTOR)
        self.plan = Suscripcion.objects.create(user=producer, detalle="Plan de prueba", precio=1190)

    def cart(self, **changes):
        data = dict(buyer=self.buyer, kind="CART", amount_clp=1190,
                    cart_snapshot=[{"venta_id": 1, "track_id": 1, "precio": 1000, "iva": 190}])
        data.update(changes)
        return PaymentOrder(**data)

    def subscription(self, **changes):
        data = dict(buyer=self.buyer, kind="SUBSCRIPTION", amount_clp=1190, subscription=self.plan,
                    subscription_snapshot={"detalle": "Plan de prueba", "descripcion": "", "beneficios": [],
                                           "precio": 1190, "duracion_cantidad": 1, "duracion_unidad": "meses"})
        data.update(changes)
        return PaymentOrder(**data)

    def save_order(self, row):
        row.full_clean()
        row.save(force_insert=True)
        return row

    def rejects_db(self, row):
        with self.assertRaises(IntegrityError), transaction.atomic():
            row.save(force_insert=True)

    def test_cart_creates_only_neutral_order(self):
        row = self.save_order(self.cart())
        self.assertEqual(row.status, "OPEN")
        self.assertEqual(row.currency, "CLP")
        self.assertFalse(WebpayTransaction.objects.exists())

    def test_subscription_snapshot(self):
        row = self.save_order(self.subscription())
        self.assertEqual(row.subscription_id, self.plan.pk)
        self.assertEqual(row.subscription_snapshot["precio"], 1190)

    def test_other_buyer_can_order(self):
        a = self.save_order(self.cart())
        b = self.save_order(self.cart(buyer=self.other))
        self.assertNotEqual(a.public_id, b.public_id)

    def test_one_open_order_across_kinds(self):
        self.save_order(self.cart())
        self.rejects_db(self.subscription())

    def test_review_blocks_new_order(self):
        self.save_order(self.cart(status="REVIEW_REQUIRED"))
        self.rejects_db(self.cart())

    def test_cancelled_history_does_not_block_new(self):
        self.save_order(self.cart(status="CANCELLED"))
        self.save_order(self.cart())
        self.assertEqual(PaymentOrder.objects.count(), 2)

    def test_amount_currency_status_db_constraints(self):
        for change in ({"amount_clp": 0}, {"amount_clp": 100000000}, {"currency": "USD"}, {"status": "AUTHORIZED"}):
            with self.subTest(change=change):
                self.rejects_db(self.cart(**change))

    def test_kind_snapshot_db_constraints(self):
        for row in (self.cart(cart_snapshot=[]), self.cart(subscription=self.plan),
                    self.subscription(subscription=None), self.subscription(subscription_snapshot={}),
                    self.cart(kind="UNKNOWN")):
            self.rejects_db(row)

    def test_wrong_cart_total_and_duplicates(self):
        row = self.cart()
        for change in ({"amount_clp": 1191}, {"cart_snapshot": row.cart_snapshot * 2},
                       {"cart_snapshot": [{**row.cart_snapshot[0], "precio": True}]}):
            with self.subTest(change=change), self.assertRaises(ValidationError):
                self.cart(**change).full_clean()

    def test_wrong_subscription_snapshot(self):
        row = self.subscription()
        for change in ({"precio": 1}, {"duracion_cantidad": 0}, {"duracion_unidad": "invalid"}, {"penalty_policy": {}}):
            with self.subTest(change=change), self.assertRaises(ValidationError):
                self.subscription(subscription_snapshot={**row.subscription_snapshot, **change}).full_clean()
