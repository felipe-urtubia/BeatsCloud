import unittest
from .paypal_academic_producer import producer_projection
from .test_paypal_academic_evidence import cart, plan, NOW
from .paypal_academic_evidence import verified_test_evidence

class AcademicProducerTests(unittest.TestCase):
    def test_only_own_line(self):
        row=verified_test_evidence(cart(),owner_id=3,now=NOW)
        a,b=producer_projection(row,tracks={42:'Own'},plans=set(),exact_sale=lambda line:True)
        self.assertEqual(len(a),1); self.assertEqual(a[0]['track_id'],42); self.assertEqual(a[0]['amount_clp'],1190); self.assertFalse(b)
        for private in ('owner_id','attempt_id','amount_minor','buyer_id','merchant_fingerprint'):
            self.assertNotIn(private,a[0])
    def test_exact_sale_required(self):
        row=verified_test_evidence(cart(),owner_id=3,now=NOW)
        self.assertEqual(producer_projection(row,tracks={42:'Own'},plans=set(),exact_sale=lambda line:False),([],[]))
    def test_other_owner(self):
        row=verified_test_evidence(cart(),owner_id=3,now=NOW)
        self.assertEqual(producer_projection(row,tracks={99:'Other'},plans=set(),exact_sale=lambda line:True),([],[]))
    def test_plan_scope(self):
        row=verified_test_evidence(plan(),owner_id=3,now=NOW); row.update(expires_at=NOW.isoformat(),active=False)
        self.assertEqual(producer_projection(row,tracks={},plans=set(),exact_sale=lambda line:True),([],[]))
        a,b=producer_projection(row,tracks={},plans={row['subscription_id']},exact_sale=lambda line:True)
        self.assertFalse(a); self.assertEqual(len(b),1); self.assertFalse(b[0]['active']); self.assertNotIn('buyer_id',b[0])
    def test_live_rejected(self):
        row=verified_test_evidence(cart(),owner_id=3,now=NOW); row['environment']='LIVE'
        with self.assertRaises(ValueError): producer_projection(row,tracks={42:'Own'},plans=set(),exact_sale=lambda line:True)
