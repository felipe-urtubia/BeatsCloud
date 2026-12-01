import unittest
from datetime import datetime, timezone, timedelta
from unittest.mock import patch, Mock, call
from types import SimpleNamespace
from .paypal_academic_delivery import periods_from_evidence, merge_periods, verified_cart_lines, close_academic_cart
from .test_paypal_academic_evidence import cart, plan, NOW
from .paypal_academic_evidence import EvidenceError


def period(start, active=True, plan_id=8):
    return dict(kind='SUBSCRIPTION', subscription_id=plan_id, completed_at=start.isoformat(),
        expires_at=(start+timedelta(days=30)).isoformat(), active=active, amount_clp=5000,
        snapshot=dict(duracion_cantidad=1,duracion_unidad='meses',beneficios=['Prueba']))


class AcademicDeliveryTests(unittest.TestCase):
    def test_cart_exact_lines(self):
        lines=verified_cart_lines(cart(),buyer_id=3,now=NOW)
        self.assertEqual([(x['venta_id'],x['track_id'],x['amount_clp']) for x in lines],[(18,42,1190),(19,43,2380)])
    def test_cart_wrong_owner(self):
        with self.assertRaises(EvidenceError): verified_cart_lines(cart(),buyer_id=4,now=NOW)
    def test_cart_live_rejected(self):
        o=cart(); o.sandbox_completed_attempt.environment='LIVE'
        with self.assertRaises(EvidenceError): verified_cart_lines(o,buyer_id=3,now=NOW)
    def test_plan_not_cart(self): self.assertEqual(verified_cart_lines(plan(),buyer_id=3,now=NOW),[])
    def test_active(self):
        p=periods_from_evidence([period(NOW)])[8]; self.assertTrue(p['active']); self.assertEqual(p['environment'],'TEST'); self.assertEqual(p['contract']['beneficios'],['Prueba'])
    def test_expired(self): self.assertFalse(periods_from_evidence([period(NOW,False)])[8]['active'])
    def test_latest(self):
        p=periods_from_evidence([period(NOW,False),period(NOW-timedelta(days=2),True)])[8]; self.assertFalse(p['active'])
    def test_merge_preserves_newer_webpay(self):
        prior={8:dict(starts_at=NOW,active=True)}
        self.assertTrue(merge_periods(prior,periods_from_evidence([period(NOW-timedelta(days=1),False)]))[8]['active'])
    def test_merge_newer_test(self):
        prior={8:dict(starts_at=NOW-timedelta(days=2),active=False)}
        self.assertTrue(merge_periods(prior,periods_from_evidence([period(NOW)]))[8]['active'])
    def test_empty_and_cart(self): self.assertEqual(periods_from_evidence([dict(kind='CART')]),{})
    def test_close_matches_exact_owner_price_and_track(self):
        manager=Mock(); models=SimpleNamespace(Venta=SimpleNamespace(objects=manager),Usuario=SimpleNamespace(ARTISTA=1))
        with patch.dict('sys.modules', {'app.models':models}): close_academic_cart(cart(),buyer_id=3,now=NOW)
        self.assertEqual(manager.filter.call_args_list,[call(pk=18,usuario_id__user_id=3,usuario_id__tipo_usu=1,track_id=42,precio=1000,iva=190,precio_total=1190,completada=False),call(pk=19,usuario_id__user_id=3,usuario_id__tipo_usu=1,track_id=43,precio=2000,iva=380,precio_total=2380,completada=False)])
        self.assertEqual(manager.filter.return_value.update.call_args_list,[call(completada=True),call(completada=True)])
    def test_close_invalid_no_writes(self):
        manager=Mock(); models=SimpleNamespace(Venta=SimpleNamespace(objects=manager),Usuario=SimpleNamespace(ARTISTA=1))
        with patch.dict('sys.modules', {'app.models':models}):
            with self.assertRaises(EvidenceError): close_academic_cart(cart(),buyer_id=4,now=NOW)
        manager.filter.assert_not_called()
    def test_close_subscription_no_cart_mutation(self):
        manager=Mock(); models=SimpleNamespace(Venta=SimpleNamespace(objects=manager),Usuario=SimpleNamespace(ARTISTA=1))
        with patch.dict('sys.modules', {'app.models':models}): close_academic_cart(plan(),buyer_id=3,now=NOW)
        manager.filter.assert_not_called()
