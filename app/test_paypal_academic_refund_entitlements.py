"""A simulated refund revokes only its exact academic membership; no money moves."""
from decimal import Decimal
from unittest.mock import patch
from django.test import TestCase, override_settings
from django.utils import timezone
from . import test_paypal_academic_refund_confirmation as fixture
from .models import PaymentOrder, PaymentAttempt, Suscripcion, WebpayTransaction
from .paypal_sandbox_completion import complete_sandbox_order
from .paypal_academic_evidence import academic_orders_for, academic_active_plan_ids
from .paypal_academic_receipts import receipt_rows
from .paypal_academic_producer import producer_receipts
from .subscription_membership import active_subscription_ids, has_active_subscription, subscription_periods


@override_settings(SECURE_SSL_REDIRECT=False)
class AcademicRefundEntitlementTests(TestCase):
    post = fixture.AcademicRefundConfirmationTests.post
    submit = fixture.AcademicRefundConfirmationTests.submit
    start = fixture.AcademicRefundConfirmationTests.start
    defense = fixture.AcademicRefundConfirmationTests.defense
    assert_status = fixture.AcademicRefundConfirmationTests.assert_status
    resolve = fixture.AcademicRefundConfirmationTests.resolve
    register = fixture.AcademicRefundConfirmationTests.register
    confirm = fixture.AcademicRefundConfirmationTests.confirm

    def setUp(self):
        fixture.AcademicRefundConfirmationTests.setUp(self)
        self.runtime = patch('beatcloud.academic_sandbox_runtime.academic_runtime_ready', return_value=True)
        self.runtime.start()
        self.addCleanup(self.runtime.stop)

    def assert_access(self, active, *, now=None):
        now = now or timezone.now()
        self.assertEqual(has_active_subscription(self.buyer.pk, self.plan.pk, now), active)
        self.assertEqual(self.plan.pk in active_subscription_ids(self.buyer.pk, now), active)
        self.assertEqual(subscription_periods(self.buyer.pk, now)[self.plan.pk]['active'], active)

    def academic_row(self, user, order, now=None):
        rows = academic_orders_for(user, now=now)
        return next(r for r in rows if r['order_id']==str(order.public_id))

    def new_order(self, *, buyer=None, plan=None, suffix):
        buyer=buyer or self.buyer
        plan=plan or self.plan
        snapshot=dict(detalle=plan.detalle, descripcion=plan.descripcion, beneficios=plan.beneficios,
            precio=plan.precio, duracion_cantidad=plan.duracion_cantidad, duracion_unidad=plan.duracion_unidad)
        order=PaymentOrder.objects.create(buyer=buyer, kind='SUBSCRIPTION', amount_clp=plan.precio,
            subscription=plan, subscription_snapshot=snapshot)
        attempt=PaymentAttempt.objects.create(order=order, provider='PAYPAL', environment='TEST',
            merchant_fingerprint='a'*64, currency='USD', amount_minor=plan.precio//10,
            exchange_rate_clp_per_usd=Decimal('1000'), provider_reference='ORDER-'+suffix,
            capture_reference='CAPTURE-'+suffix, capture_verified_at=timezone.now(), status='CAPTURED')
        order.status='REVIEW_REQUIRED'; order.save(update_fields=['status'])
        # Use the established state transition, but suppress academic delivery at completion.
        with override_settings(DEBUG=True, PAYPAL_SANDBOX_ENABLED=True, BEATSCLOUD_ACADEMIC_SANDBOX=False):
            with patch('beatcloud.academic_sandbox_runtime.academic_runtime_ready', return_value=False):
                complete_sandbox_order(buyer_id=buyer.pk, attempt_id=attempt.public_id)
        order.refresh_from_db()
        self.assertEqual(order.status,'TEST_COMPLETED')
        return order

    def test_expired_without_refund_not_revoked(self):
        from datetime import datetime, timedelta
        row = self.academic_row(self.buyer,self.order)
        later = datetime.fromisoformat(row['expires_at']) + timedelta(seconds=1)
        after = self.academic_row(self.buyer,self.order,now=later)
        self.assertFalse(after['active']); self.assertFalse(after['revoked'])

    def test_pending_request_preserves_access(self):
        self.assert_access(True)
        self.register()
        self.assert_access(True)
        self.assertIn(self.plan.pk, academic_active_plan_ids(self.buyer))
        self.assertTrue(self.academic_row(self.buyer,self.order)['active'])
        self.assertFalse(self.academic_row(self.buyer,self.order)['revoked'])
        self.assertFalse(subscription_periods(self.buyer.pk)[self.plan.pk]['revoked'])

    def test_confirmed_refund_revokes_access_and_preserves_history(self):
        before=self.academic_row(self.buyer,self.order)
        request,_=self.register(); confirmation,_=self.confirm(request)
        self.assert_access(False)
        self.assertNotIn(self.plan.pk, academic_active_plan_ids(self.buyer))
        after=self.academic_row(self.buyer,self.order)
        self.assertFalse(after['active'])
        self.assertTrue(after['revoked'])
        self.assertTrue(subscription_periods(self.buyer.pk)[self.plan.pk]['revoked'])
        from datetime import datetime, timedelta
        later = datetime.fromisoformat(after['expires_at']) + timedelta(seconds=1)
        self.assertTrue(self.academic_row(self.buyer,self.order,now=later)['revoked'])
        for key in ('order_id','attempt_id','status','amount_clp','completed_at','expires_at','snapshot'):
            self.assertEqual(before[key],after[key],key)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status,'TEST_COMPLETED')
        self.assertIsNone(self.order.commercial_fulfilled_at)
        self.assertTrue(self.academic_row(self.buyer,self.order,now=before_time(confirmation))['active'])

    def test_receipts_buyer_and_producer_agree(self):
        request,_=self.register(); self.confirm(request)
        now=timezone.now()
        row=receipt_rows(self.buyer,now=now)['subscriptions'][0]
        self.assertEqual(row['order_id'],str(self.order.public_id))
        self.assertFalse(row['active']); self.assertEqual(row['benefits'],[])
        self.assertEqual(row['status'],'TEST_COMPLETED')
        seller=producer_receipts(self.producer,page=1,now=now)['subscriptions'][0]
        self.assertEqual(seller['order_id'],row['order_id']); self.assertFalse(seller['active'])
        self.assertEqual(seller['expires_at'],row['expires_at'])
        self.assertTrue(row['revoked']); self.assertTrue(seller['revoked'])

    def test_another_buyer_and_plan_preserved(self):
        other=self.new_order(buyer=self.other,suffix='OTHER')
        plan=Suscripcion.objects.create(user=self.producer,detalle='Otro plan TEST',precio=5000,
            descripcion='Prueba',beneficios=['Otro'],duracion_cantidad=1,duracion_unidad='meses')
        different=self.new_order(plan=plan,suffix='PLAN')
        request,_=self.register(); self.confirm(request)
        self.assert_access(False)
        self.assertTrue(has_active_subscription(self.other.pk,self.plan.pk))
        self.assertTrue(has_active_subscription(self.buyer.pk,plan.pk))
        self.assertTrue(self.academic_row(self.other,other)['active'])
        self.assertTrue(self.academic_row(self.buyer,different)['active'])

    def test_newer_paypal_renewal_preserved(self):
        request,_=self.register(); self.confirm(request)
        renewal=self.new_order(suffix='RENEW')
        self.assert_access(True)
        self.assertFalse(self.academic_row(self.buyer,self.order)['active'])
        self.assertTrue(self.academic_row(self.buyer,renewal)['active'])
        self.assertFalse(subscription_periods(self.buyer.pk)[self.plan.pk]['revoked'])

    def test_newer_webpay_membership_preserved(self):
        request,_=self.register(); self.confirm(request)
        payment=WebpayTransaction.objects.create(user=self.buyer,buy_order='g3b4c-webpay',session_id='fixture',
            amount=5000,suscripcion=self.plan,suscripcion_snapshot=self.snapshot,status='AUTHORIZED',
            fulfilled_at=timezone.now(),suscripcion_duracion_cantidad=1,suscripcion_duracion_unidad='meses')
        self.assert_access(True)
        self.assertFalse(self.academic_row(self.buyer,self.order)['active'])
        payment.refresh_from_db(); self.assertEqual(payment.status,'AUTHORIZED')


def before_time(confirmation):
    from datetime import timedelta
    return confirmation.created_at-timedelta(microseconds=1)
