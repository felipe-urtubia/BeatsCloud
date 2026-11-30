"""Pruebas de aceptacion comercial sin efectos economicos."""
import json
from django.contrib.auth.models import User
from django.db import IntegrityError, transaction
from django.db.models.deletion import ProtectedError
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from .models import SubscriptionPenaltyPolicyAcceptance as Acceptance, SubscriptionBreachResolution, Usuario
from .subscription_penalty_policy import current_policy, accepted_policy_for_contract
from .models import SubscriptionPenaltyPolicyVersion as Version

# Condiciones ficticias exclusivamente para pruebas.
POLICY = {"version": "test-v1", "text": "Condiciones ficticias de prueba: multa y devolucion integral.", "fine_amount_clp": 1000}


@override_settings(SECURE_SSL_REDIRECT=False, SUBSCRIPTION_PENALTY_POLICY=POLICY)
class SubscriptionPenaltyPolicyTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.producer = Usuario.objects.create(user=User.objects.create_user(username="policy_producer"), tipo_usu=Usuario.PRODUCTOR)
        cls.other = Usuario.objects.create(user=User.objects.create_user(username="policy_other"), tipo_usu=Usuario.PRODUCTOR)
        cls.artist = Usuario.objects.create(user=User.objects.create_user(username="policy_artist"), tipo_usu=Usuario.ARTISTA)

    def setUp(self):
        self.url = reverse("api_subscription_penalty_policy")
        self.client.force_login(self.producer.user)
        self.owner = str(self.producer.user_id)

    def get(self):
        return self.client.get(self.url, HTTP_X_REPORT_OWNER=self.owner)

    def submit(self, **changes):
        policy = current_policy() or {"version": "test-v1", "digest": "x"*64}
        data = {"version": policy["version"], "digest": policy["digest"], "accept": True}
        data.update(changes)
        return self.client.post(self.url, json.dumps(data), content_type="application/json", HTTP_X_REPORT_OWNER=self.owner)

    def test_01_read_terms_no_implicit_acceptance(self):
        data = self.get().json()
        self.assertTrue(data["enabled"])
        self.assertFalse(data["accepted"])
        self.assertEqual(data["policy"]["refund_percent"], 100)
        self.assertEqual(data["policy"]["fine_amount_clp"], 1000)
        self.assertFalse(Acceptance.objects.exists())

    def test_02_explicit_acceptance(self):
        self.assertEqual(self.submit().status_code, 201)
        row = Acceptance.objects.get()
        self.assertEqual(row.producer_id, self.producer.pk)
        self.assertEqual(row.digest, current_policy()["digest"])
        self.assertEqual(row.policy_text, POLICY["text"])
        self.assertTrue(self.get().json()["accepted"])
        self.assertFalse(SubscriptionBreachResolution.objects.exists())

    def test_03_duplicate_idempotent(self):
        self.assertEqual(self.submit().status_code, 201)
        before = Acceptance.objects.get().accepted_at
        self.assertEqual(self.submit().status_code, 200)
        self.assertEqual(Acceptance.objects.count(), 1)
        self.assertEqual(Acceptance.objects.get().accepted_at, before)

    def test_04_invalid_payload(self):
        for changes in ({"accept": False}, {"accept": 1}, {"fine_amount_clp": 1}, {"producer_id": self.other.pk}):
            with self.subTest(changes=changes):
                self.assertEqual(self.submit(**changes).status_code, 400)
        self.assertFalse(Acceptance.objects.exists())

    def test_05_stale_terms(self):
        self.assertEqual(self.submit(version="old").status_code, 409)
        self.assertEqual(self.submit(digest="0"*64).status_code, 409)
        self.assertFalse(Acceptance.objects.exists())

    def test_06_disabled_and_invalid_config(self):
        for value in (None, {**POLICY, "fine_amount_clp": True}, {**POLICY, "fine_amount_clp": 0}, {**POLICY, "version": "bad version"}, {**POLICY, "text": " "}):
            with self.subTest(value=value), self.settings(SUBSCRIPTION_PENALTY_POLICY=value):
                self.assertFalse(self.get().json()["enabled"])
                self.assertEqual(self.submit().status_code, 503)
        self.assertFalse(Acceptance.objects.exists())

    def test_07_new_version_requires_acceptance(self):
        self.assertEqual(self.submit().status_code, 201)
        with self.settings(SUBSCRIPTION_PENALTY_POLICY={**POLICY, "version": "test-v2", "fine_amount_clp": 2000}):
            self.assertFalse(self.get().json()["accepted"])
            self.assertEqual(self.submit().status_code, 201)
        self.assertEqual(Acceptance.objects.count(), 2)
        self.assertEqual(Acceptance.objects.get(version="test-v1").fine_amount_clp, 1000)

    def test_08_reused_version_fails_closed(self):
        self.assertEqual(self.submit().status_code, 201)
        with self.settings(SUBSCRIPTION_PENALTY_POLICY={**POLICY, "fine_amount_clp": 2000}):
            data = self.get().json()
            self.assertFalse(data["accepted"])
            self.assertTrue(data["version_conflict"])
            self.assertEqual(self.submit().status_code, 409)
        self.assertEqual(Acceptance.objects.get().fine_amount_clp, 1000)

    def test_09_other_producer_isolation(self):
        self.assertEqual(self.submit().status_code, 201)
        self.client.force_login(self.other.user)
        self.assertEqual(self.get().status_code, 409)
        self.owner = str(self.other.user_id)
        self.assertFalse(self.get().json()["accepted"])
        self.assertEqual(self.submit().status_code, 201)
        self.assertEqual(Acceptance.objects.count(), 2)

    def test_10_access_denied(self):
        self.client.force_login(self.artist.user)
        self.owner = str(self.artist.user_id)
        self.assertEqual(self.get().status_code, 403)
        self.assertEqual(self.submit().status_code, 403)
        self.client.logout()
        self.assertEqual(self.get().status_code, 401)
        self.assertEqual(self.submit().status_code, 401)
        self.assertFalse(Acceptance.objects.exists())

    def test_11_closed_account_and_csrf(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.producer.user)
        self.assertEqual(client.post(self.url, "{}", content_type="application/json", HTTP_X_REPORT_OWNER=self.owner).status_code, 403)
        Usuario.objects.filter(pk=self.producer.pk).update(cuenta_cerrada_en=timezone.now())
        self.assertEqual(self.get().status_code, 401)
        self.assertEqual(self.submit().status_code, 401)
        self.assertFalse(Acceptance.objects.exists())

    def test_12_database_constraints_and_protection(self):
        self.assertEqual(self.submit().status_code, 201)
        row = Acceptance.objects.get()
        with self.assertRaises(IntegrityError), transaction.atomic():
            Acceptance.objects.create(producer=self.producer, version=row.version, digest=row.digest, policy_text=row.policy_text, fine_amount_clp=1000)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Acceptance.objects.filter(pk=row.pk).update(fine_amount_clp=0)
        with self.assertRaises(ProtectedError):
            self.producer.delete()

    def test_13_global_version_conflict_other_producer(self):
        self.assertEqual(self.submit().status_code, 201)
        self.client.force_login(self.other.user)
        self.owner = str(self.other.user_id)
        with self.settings(SUBSCRIPTION_PENALTY_POLICY={**POLICY, "fine_amount_clp": 2000}):
            data = self.get().json()
            self.assertFalse(data["accepted"])
            self.assertTrue(data["version_conflict"])
            self.assertEqual(self.submit().status_code, 409)
            with self.assertRaises(ValueError):
                accepted_policy_for_contract(self.other.pk)
        self.assertEqual(Acceptance.objects.count(), 1)
        self.assertEqual(Version.objects.get(pk=POLICY["version"]).fine_amount_clp, 1000)

    def test_14_shared_version_identical_terms(self):
        self.assertEqual(self.submit().status_code, 201)
        self.client.force_login(self.other.user)
        self.owner = str(self.other.user_id)
        self.assertEqual(self.submit().status_code, 201)
        self.assertEqual(Version.objects.count(), 1)
        self.assertEqual(Acceptance.objects.count(), 2)

    def test_15_direct_insert_conflict_rejected(self):
        self.assertEqual(self.submit().status_code, 201)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Acceptance.objects.create(
                producer=self.other, version=POLICY["version"],
                digest="a" * 64, policy_text=POLICY["text"], fine_amount_clp=2000,
            )
        self.assertEqual(Acceptance.objects.count(), 1)

    def test_16_accepted_terms_immutable(self):
        self.assertEqual(self.submit().status_code, 201)
        row = Acceptance.objects.get()
        for change in ({"fine_amount_clp": 2000}, {"digest": "a" * 64},
                       {"version": "new"}, {"policy_text": "Different terms"},
                       {"producer_id": self.other.pk}):
            with self.subTest(change=change):
                with self.assertRaises(IntegrityError), transaction.atomic():
                    Acceptance.objects.filter(pk=row.pk).update(**change)

    def test_17_global_version_immutable(self):
        self.assertEqual(self.submit().status_code, 201)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Version.objects.filter(pk=POLICY["version"]).update(fine_amount_clp=2000)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Version.objects.filter(pk=POLICY["version"]).delete()

    def test_18_version_reserved_and_acceptance_deletion_denied(self):
        self.assertEqual(self.submit().status_code, 201)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Acceptance.objects.all().delete()
        self.assertEqual(Acceptance.objects.count(), 1)
        self.assertEqual(Version.objects.count(), 1)
        with self.settings(SUBSCRIPTION_PENALTY_POLICY={**POLICY, "fine_amount_clp": 2000}):
            self.assertTrue(self.get().json()["version_conflict"])
            self.assertEqual(self.submit().status_code, 409)

    def test_19_acceptance_timestamp_immutable(self):
        from datetime import timedelta
        self.assertEqual(self.submit().status_code, 201)
        row = Acceptance.objects.get()
        with self.assertRaises(IntegrityError), transaction.atomic():
            Acceptance.objects.filter(pk=row.pk).update(accepted_at=row.accepted_at + timedelta(seconds=1))
        original = row.accepted_at
        row.refresh_from_db()
        self.assertEqual(row.accepted_at, original)
