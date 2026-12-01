import unittest
from types import SimpleNamespace as NS
from unittest.mock import patch
from .paypal_academic_receipts import academic_document, has_academic_track, receipt_rows
from .test_paypal_academic_evidence import cart, plan, NOW
from .paypal_academic_evidence import verified_test_evidence


def evidence(): return verified_test_evidence(cart(),owner_id=3,now=NOW)


class AcademicReceiptTests(unittest.TestCase):
    def test_test_document(self):
        row=evidence(); doc=academic_document(row,row['lines'][0],key='test-key')
        self.assertEqual(doc['record_type'],'academic_test_receipt'); self.assertFalse(doc['commercial_validity']); self.assertTrue(doc['verified']); self.assertTrue(doc['license_code'].startswith('TEST-')); self.assertEqual(doc['amount_clp'],1190)
    def test_stable(self):
        row=evidence(); line=row['lines'][0]
        self.assertEqual(academic_document(row,line,key='test-key'),academic_document(row,line,key='test-key'))
    def test_distinct_tracks(self):
        row=evidence(); a,b=row['lines']
        self.assertNotEqual(academic_document(row,a,key='test-key')['verification_hash'],academic_document(row,b,key='test-key')['verification_hash'])
    def test_wrong_line(self):
        row=evidence()
        with self.assertRaises(ValueError): academic_document(row,dict(row['lines'][0],track_id=123),key='test-key')
    def test_live(self):
        row=evidence(); row['environment']='LIVE'
        with self.assertRaises(ValueError): academic_document(row,row['lines'][0],key='test-key')
    def test_commercial(self):
        row=evidence(); row['commercial_entitlements_granted']=True
        with self.assertRaises(ValueError): academic_document(row,row['lines'][0],key='test-key')
    def test_owner_changes_signature(self):
        row=evidence(); a=academic_document(row,row['lines'][0],key='test-key'); row['owner_id']='4'
        self.assertNotEqual(a['verification_hash'],academic_document(row,row['lines'][0],key='test-key')['verification_hash'])
    def test_track_scope(self):
        with patch('app.paypal_academic_evidence.academic_track_ids',return_value={42}):
            self.assertTrue(has_academic_track(NS(),42)); self.assertFalse(has_academic_track(NS(),43)); self.assertFalse(has_academic_track(NS(),True))
    def test_receipts_private_fields_and_multi_track(self):
        r=evidence(); s=verified_test_evidence(plan(),owner_id=3,now=NOW); s.update(active=True,expires_at=NOW.isoformat())
        tracks={42:NS(pk=42,nombre_track='A',storage_backend='r2',r2_object_key='private/key',media_status='ready'),43:NS(pk=43,nombre_track='B',storage_backend='local',track='file',media_status='ready')}
        mods={'app.license_service':NS(_signing_keys=lambda:('test-key',)), 'app.models':NS(Track=NS(objects=NS(in_bulk=lambda ids:tracks))), 'app.r2_visibility':NS(is_media_ready=lambda t:t.media_status=='ready')}
        with patch.dict('sys.modules',mods),patch('app.paypal_academic_receipts.academic_orders_for',return_value=[r,s]):
            result=receipt_rows(NS(pk=3),now=NOW)
        self.assertEqual(len(result['purchases']),2); self.assertEqual(len(result['subscriptions']),1); self.assertEqual(result['owner_id'],'3'); self.assertTrue(result['purchases'][0]['download_available']); self.assertNotIn('private/key',str(result)); self.assertNotIn('attempt_id',str(result)); self.assertFalse(result['subscriptions'][0]['commercial_validity'])
    def test_expired_no_benefits(self):
        s=verified_test_evidence(plan(),owner_id=3,now=NOW); s.update(active=False,expires_at=NOW.isoformat())
        mods={'app.license_service':NS(_signing_keys=lambda:('test-key',)), 'app.models':NS(Track=NS(objects=NS(in_bulk=lambda ids:{}))), 'app.r2_visibility':NS(is_media_ready=lambda t:False)}
        with patch.dict('sys.modules',mods),patch('app.paypal_academic_receipts.academic_orders_for',return_value=[s]):
            result=receipt_rows(NS(pk=3),now=NOW)
        self.assertEqual(result['subscriptions'][0]['benefits'],[])
