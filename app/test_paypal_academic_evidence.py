import unittest
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from types import SimpleNamespace as NS
from uuid import uuid4
from .paypal_academic_evidence import verified_test_evidence, EvidenceError

NOW = datetime(2026,12,1,12,tzinfo=timezone.utc)


def cart():
    a = NS(pk=9, order_id=8, public_id=uuid4(), environment='TEST', provider='PAYPAL',
           status='CAPTURED', currency='USD', amount_minor=357, merchant_fingerprint='a'*64,
           provider_reference='ORDER-1', capture_reference='CAPTURE-1',
           capture_verified_at=NOW-timedelta(minutes=2), exchange_rate_clp_per_usd=Decimal('1000'))
    return NS(pk=8, buyer_id=3, public_id=uuid4(), kind='CART', status='TEST_COMPLETED',
              currency='CLP', amount_clp=3570, created_at=NOW-timedelta(minutes=3),
              sandbox_completed_at=NOW-timedelta(minutes=1), sandbox_completed_attempt=a,
              sandbox_completed_attempt_id=9, commercial_fulfilled_at=None, commercial_fulfilled_attempt_id=None,
              subscription_id=None, subscription_snapshot={}, cart_snapshot=[
                  dict(venta_id=18,track_id=42,precio=1000,iva=190),
                  dict(venta_id=19,track_id=43,precio=2000,iva=380)])


def plan():
    o=cart(); o.kind='SUBSCRIPTION'; o.cart_snapshot=[]; o.subscription_id=54
    o.amount_clp=5000; o.sandbox_completed_attempt.amount_minor=500
    o.subscription_snapshot=dict(detalle='Plan existente',descripcion='Demo',beneficios=['Acceso'],
                                 precio=5000,duracion_cantidad=2,duracion_unidad='meses')
    return o


class AcademicEvidenceTests(unittest.TestCase):
    def verify(self,o,owner=3): return verified_test_evidence(o,owner_id=owner,now=NOW)
    def reject(self,o,owner=3):
        with self.assertRaises(EvidenceError): self.verify(o,owner)
    def test_multi_track(self):
        r=self.verify(cart()); self.assertEqual([x['track_id'] for x in r['lines']],[42,43]); self.assertFalse(r['commercial_entitlements_granted'])
    def test_plan_terms(self):
        r=self.verify(plan()); self.assertEqual(r['snapshot']['duracion_cantidad'],2); self.assertEqual(r['subscription_id'],54)
    def test_owner(self): self.reject(cart(),4)
    def test_order_status(self):
        for status in ('OPEN','REVIEW_REQUIRED','FULFILLED','CANCELLED'):
            o=cart(); o.status=status; self.reject(o)
    def test_environment(self):
        o=cart(); o.sandbox_completed_attempt.environment='LIVE'; self.reject(o)
    def test_provider(self):
        o=cart(); o.sandbox_completed_attempt.provider='CRYPTO'; self.reject(o)
    def test_pending(self):
        o=cart(); o.sandbox_completed_attempt.status='PENDING'; self.reject(o)
    def test_attempt_link(self):
        o=cart(); o.sandbox_completed_attempt.order_id=7; self.reject(o)
    def test_attempt_id(self):
        o=cart(); o.sandbox_completed_attempt_id=99; self.reject(o)
    def test_capture_reference(self):
        o=cart(); o.sandbox_completed_attempt.capture_reference=''; self.reject(o)
    def test_merchant(self):
        o=cart(); o.sandbox_completed_attempt.merchant_fingerprint='wrong'; self.reject(o)
    def test_amount(self):
        o=cart(); o.sandbox_completed_attempt.amount_minor=358; self.reject(o)
    def test_rate(self):
        for rate in (None,Decimal('0'),Decimal('NaN'),Decimal('Infinity')):
            o=cart(); o.sandbox_completed_attempt.exchange_rate_clp_per_usd=rate; self.reject(o)
    def test_time_order(self):
        o=cart(); o.sandbox_completed_at=NOW+timedelta(seconds=1); self.reject(o)
    def test_commercial_fields(self):
        o=cart(); o.commercial_fulfilled_attempt_id=9; self.reject(o)
    def test_duplicate_track(self):
        o=cart(); o.cart_snapshot[1]['track_id']=42; self.reject(o)
    def test_duplicate_venta(self):
        o=cart(); o.cart_snapshot[1]['venta_id']=18; self.reject(o)
    def test_wrong_total(self):
        o=cart(); o.cart_snapshot[0]['iva']=191; self.reject(o)
    def test_boolean_id(self):
        o=cart(); o.cart_snapshot[0]['track_id']=True; self.reject(o)
    def test_bad_plan(self):
        o=plan(); o.subscription_snapshot['duracion_unidad']='dias'; self.reject(o)
    def test_bad_policy_owner(self):
        o=plan(); o.subscription_snapshot.update(penalty_policy={'digest':'x','version':'1'},artist_policy_acceptance={'buyer_id':4,'digest':'x','version':'1','accepted_at':NOW.isoformat()}); self.reject(o)
    def test_snapshot_not_mutated(self):
        o=plan(); r=self.verify(o); r['snapshot']['beneficios'].append('extra'); self.assertEqual(o.subscription_snapshot['beneficios'],['Acceso'])
