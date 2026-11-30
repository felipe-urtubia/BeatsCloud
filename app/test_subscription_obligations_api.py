from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from .models import Usuario, Suscripcion, WebpayTransaction, SubscriptionReport, SubscriptionBreachResolution

@override_settings(SECURE_SSL_REDIRECT=False)
class SubscriptionObligationsApiTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.artist = Usuario.objects.create(user=User.objects.create_user(username="read_ob_artist"), tipo_usu=Usuario.ARTISTA)
        cls.producer = Usuario.objects.create(user=User.objects.create_user(username="read_ob_producer"), tipo_usu=Usuario.PRODUCTOR)
        cls.other = Usuario.objects.create(user=User.objects.create_user(username="read_ob_other"), tipo_usu=Usuario.ARTISTA)
        cls.other_producer = Usuario.objects.create(user=User.objects.create_user(username="read_ob_other_p"), tipo_usu=Usuario.PRODUCTOR)
        cls.admin = User.objects.create_superuser(username="read_ob_admin", password="test-only")
        plan = Suscripcion.objects.create(user=cls.producer, detalle="Plan actual", precio=15000)
        payment = WebpayTransaction.objects.create(user=cls.artist.user, suscripcion=plan, buy_order="ob-read-order", session_id="secret-session", webpay_token="secret-token", amount=15000, status="AUTHORIZED", fulfilled_at=timezone.now(), suscripcion_snapshot={"detalle":"Plan original"})
        report = SubscriptionReport.objects.create(artist=cls.artist, producer=cls.producer, subscription=plan, payment=payment, reason="MISSING_BENEFITS", description="Reporte de prueba sin beneficios", status="RESOLVED", resolution="Resolucion de prueba")
        cls.row = SubscriptionBreachResolution.objects.create(report=report, payment=payment, approved_by=cls.admin, policy_reference="private-policy", fine_amount_clp=1000, refund_amount_clp=15000)

    def get(self, profile, suffix="", owner=None):
        self.client.force_login(profile.user)
        return self.client.get(reverse("api_subscription_obligations")+suffix, HTTP_X_REPORT_OWNER=str(profile.user_id if owner is None else owner))

    def test_artist_only_refund(self):
        response = self.get(self.artist)
        self.assertEqual(response.status_code, 200)
        item = response.json()["obligations"][0]
        self.assertEqual(item, {"resolution_id": self.row.pk, "report_id": self.row.report_id, "transaction_id": self.row.payment_id, "title":"Plan original", "refund_amount_clp":15000, "refund_status":"PENDING", "refund_confirmed_at":None})
        self.assertIn("no-store", response["Cache-Control"])

    def test_producer_fine_and_refund(self):
        data = self.get(self.producer).json()
        self.assertEqual(data["owner_id"], str(self.producer.user_id))
        self.assertEqual(data["role"], "producer")
        item = data["obligations"][0]
        self.assertEqual(item["resolution_id"], self.row.pk)
        self.assertEqual((item["fine_amount_clp"], item["fine_status"], item["refund_status"]), (1000,"PENDING","PENDING"))
        self.assertNotIn("secret-token", str(data))
        self.assertNotIn("private-policy", str(data))
        self.assertNotIn("secret-session", str(data))

    def test_other_artist_and_producer_isolated(self):
        for profile in (self.other, self.other_producer):
            self.assertEqual(self.get(profile).json()["obligations"], [])

    def test_auth_and_identity(self):
        self.assertEqual(self.client.get(reverse("api_subscription_obligations")).status_code, 401)
        self.assertEqual(self.get(self.artist, owner=self.producer.user_id).status_code, 409)
        self.assertEqual(self.client.get(reverse("api_subscription_obligations")).status_code, 409)

    def test_read_only(self):
        self.get(self.producer)
        self.assertEqual(self.client.post(reverse("api_subscription_obligations"), {"fine_status":"CONFIRMED"}).status_code, 405)
        self.row.refresh_from_db()
        self.assertEqual(self.row.fine_status, "PENDING")

    def test_pagination_validation(self):
        self.assertEqual(self.get(self.artist, "?page=2").json()["obligations"], [])
        for query in ("?page=0", "?page=1001", "?page=1&page=2", "?producer=1", "?page=abc"):
            self.assertEqual(self.get(self.artist, query).status_code, 400)

    def test_confirmed_refund(self):
        now = timezone.now()
        SubscriptionBreachResolution.objects.filter(pk=self.row.pk).update(refund_status="CONFIRMED", refund_confirmed_at=now, refund_reference="private-confirmation")
        item = self.get(self.artist).json()["obligations"][0]
        self.assertEqual(item["refund_status"], "CONFIRMED")
        self.assertEqual(item["refund_confirmed_at"], now.isoformat())
        self.assertNotIn("refund_reference", item)

    def test_closed_account(self):
        self.get(self.artist)
        Usuario.objects.filter(pk=self.artist.pk).update(cuenta_cerrada_en=timezone.now())
        self.assertEqual(self.client.get(reverse("api_subscription_obligations"), HTTP_X_REPORT_OWNER=str(self.artist.user_id)).status_code, 401)
