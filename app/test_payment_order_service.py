from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone
from unittest.mock import patch

from .models import (Genero_Musical, HistorialCompra, PaymentAttempt, PaymentOrder,
                     Suscripcion, Track, Usuario, Venta, WebpayTransaction)
from .payment_orders import PaymentOrderError, reserve_cart_order, reserve_subscription_order, cancel_unstarted_order
from .subscription_quotes import create_quote, QuoteError
from .webpay_checkout_guard import PaymentStartBlocked, create_pending_webpay_order


class PaymentOrderServiceTests(TestCase):
    def setUp(self):
        self.buyer = User.objects.create_user(username="ddpb90-service-buyer")
        self.artist = Usuario.objects.create(user=self.buyer, tipo_usu=Usuario.ARTISTA)
        self.other = User.objects.create_user(username="ddpb90-service-other")
        Usuario.objects.create(user=self.other, tipo_usu=Usuario.ARTISTA)
        producer = Usuario.objects.create(user=User.objects.create_user(username="ddpb90-service-producer"), tipo_usu=Usuario.PRODUCTOR)
        self.plan = Suscripcion.objects.create(user=producer, detalle="Plan servicio", precio=1190)
        genre = Genero_Musical.objects.create(descripcion=Genero_Musical.POP)
        self.track = Track.objects.create(nombre_track="Track servicio", precio=1000, usuario=producer,
            genero=genre, track="canciones/service.mp3", preview="previews/service.mp3", media_status="ready")
        self.sale = Venta.objects.create(detalle="Track servicio", fecha=timezone.now().date(), precio=1000,
            iva=190, precio_total=1190, usuario_id=self.artist, track=self.track)

    def cart(self, **changes):
        args = dict(buyer_id=self.buyer.pk, expected_amount_clp=1190)
        args.update(changes)
        return reserve_cart_order(**args)

    def subscription(self, **changes):
        args = dict(buyer_id=self.buyer.pk, subscription_id=self.plan.pk,
                    quote_token=create_quote(self.buyer.pk, self.plan)["quote_token"])
        args.update(changes)
        return reserve_subscription_order(**args)

    def test_reserves_server_cart_without_delivery(self):
        order = self.cart()
        self.assertEqual(order.amount_clp, 1190)
        self.assertEqual(order.cart_snapshot, [dict(venta_id=self.sale.pk, track_id=self.track.pk, precio=1000, iva=190)])
        self.assertFalse(PaymentAttempt.objects.exists())
        self.assertFalse(WebpayTransaction.objects.exists())
        self.assertFalse(HistorialCompra.objects.exists())
        self.sale.refresh_from_db()
        self.assertFalse(self.sale.completada)

    def test_rejects_wrong_total(self):
        for value in (1, True, "1190", 0):
            with self.subTest(value=value), self.assertRaises(PaymentOrderError):
                self.cart(expected_amount_clp=value)
        self.assertFalse(PaymentOrder.objects.exists())

    def test_empty_or_foreign_cart(self):
        with self.assertRaises(PaymentOrderError):
            self.cart(buyer_id=self.other.pk)

    def test_non_artist(self):
        with self.assertRaises(PaymentOrderError):
            self.cart(buyer_id=self.plan.user.user_id)

    def test_inactive_buyer(self):
        self.buyer.is_active = False
        self.buyer.save(update_fields=["is_active"])
        with self.assertRaises(PaymentOrderError):
            self.cart()

    def test_retired_or_not_ready(self):
        for updates in (dict(is_retired=True), dict(is_retired=False, media_status="pending")):
            Track.objects.filter(pk=self.track.pk).update(**updates)
            with self.assertRaises(PaymentOrderError):
                self.cart()

    def test_already_purchased(self):
        HistorialCompra.objects.create(usuario=self.artist, track=self.track)
        with self.assertRaises(PaymentOrderError):
            self.cart()

    def test_price_changed(self):
        Track.objects.filter(pk=self.track.pk).update(precio=2000)
        with self.assertRaises(PaymentOrderError):
            self.cart()

    def test_webpay_pending_blocks_reservation(self):
        WebpayTransaction.objects.create(user=self.buyer, buy_order="ddpb90-service-wp", session_id="fixture", amount=1190)
        with self.assertRaises(PaymentOrderError):
            self.cart()

    def test_alternate_blocks_webpay_and_other_order(self):
        order = self.cart()
        with self.assertRaises(PaymentOrderError):
            self.subscription()
        with patch("app.webpay_reconciliation.reconcile_stale_pending_for_user"), self.assertRaises(PaymentStartBlocked):
            create_pending_webpay_order(user=self.buyer, amount=1190, cart_snapshot=order.cart_snapshot)

    def test_subscription_snapshot(self):
        order = self.subscription()
        self.assertEqual(order.subscription_id, self.plan.pk)
        self.assertEqual(order.subscription_snapshot["duracion_unidad"], "meses")
        self.assertEqual(order.subscription_snapshot["precio"], 1190)
        self.assertFalse(WebpayTransaction.objects.exists())

    def test_subscription_quote_changed(self):
        quote = create_quote(self.buyer.pk, self.plan)["quote_token"]
        self.plan.precio = 2000
        self.plan.save(update_fields=["precio"])
        with self.assertRaises(QuoteError):
            self.subscription(quote_token=quote)

    def test_quote_other_buyer(self):
        quote = create_quote(self.other.pk, self.plan)["quote_token"]
        with self.assertRaises(QuoteError):
            self.subscription(quote_token=quote)

    def test_active_membership_blocks(self):
        WebpayTransaction.objects.create(user=self.buyer, buy_order="ddpb90-active", session_id="fixture", amount=1190,
            suscripcion=self.plan, status="AUTHORIZED", fulfilled_at=timezone.now())
        with self.assertRaises(PaymentOrderError):
            self.subscription()

    def test_cancel_owned_unstarted_and_retry(self):
        order = self.cart()
        with self.assertRaises(PaymentOrderError):
            cancel_unstarted_order(buyer_id=self.other.pk, public_id=order.public_id)
        for _ in range(2):
            self.assertEqual(cancel_unstarted_order(buyer_id=self.buyer.pk, public_id=order.public_id).status, "CANCELLED")
        self.assertNotEqual(self.cart().pk, order.pk)

    def test_cancel_with_attempt_refused(self):
        order = self.cart()
        PaymentAttempt.objects.create(order=order, provider="PAYPAL", environment="TEST", merchant_fingerprint="a"*64,
                                      currency="USD", amount_minor=125)
        with self.assertRaises(PaymentOrderError):
            cancel_unstarted_order(buyer_id=self.buyer.pk, public_id=order.public_id)
        order.refresh_from_db()
        self.assertEqual(order.status, "OPEN")
