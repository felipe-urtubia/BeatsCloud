"""Opt-in integrated browser test: real Django/PostgreSQL, simulated Webpay."""
import json
import os
import subprocess
from pathlib import Path
from unittest.mock import Mock, patch

from django.conf import settings
from django.contrib.auth.models import User
from django.test import LiveServerTestCase, override_settings
from django.urls import reverse

from .models import Suscripcion, Usuario, WebpayTransaction


@override_settings(
    SESSION_ENGINE='django.contrib.sessions.backends.db',
    SESSION_COOKIE_SECURE=False, SESSION_COOKIE_DOMAIN=None,
    CSRF_COOKIE_SECURE=False, CSRF_COOKIE_DOMAIN=None,
    SECURE_SSL_REDIRECT=False, ALLOWED_HOSTS=['localhost', '127.0.0.1'],
)
class DDPB62LiveBrowserTest(LiveServerTestCase):
    def test_full_subscription_checkout(self):
        if not os.environ.get('DDPB62_LIVE_TEST') == '1':
            self.fail('Run via the isolated DDPB62 script.')
        artist = User.objects.create_user(username='ddpb62_live_artist')
        profile = Usuario.objects.create(user=artist, tipo_usu=Usuario.ARTISTA)
        producer = User.objects.create_user(username='ddpb62_live_producer')
        producer_profile = Usuario.objects.create(user=producer, tipo_usu=Usuario.PRODUCTOR)
        plan = Suscripcion.objects.create(
            user=producer_profile, detalle='DDPB62 Plan Integral',
            descripcion='Condiciones integrales de prueba', beneficios=['Mezcla integral'],
            precio=15000, duracion_cantidad=1, duracion_unidad='meses', activo=True,
        )
        from django.test import Client
        artist_client, producer_client = Client(), Client()
        artist_client.force_login(artist)
        producer_client.force_login(producer)
        artist_session = artist_client.cookies[settings.SESSION_COOKIE_NAME].value
        producer_session = producer_client.cookies[settings.SESSION_COOKIE_NAME].value
        provider = Mock()
        token = 'ddpb62-simulated-token'
        def create(order, session, amount, return_url):
            self.assertEqual(amount, 15000)
            self.assertTrue(return_url.startswith(self.live_server_url + '/'))
            self.assertTrue(WebpayTransaction.objects.filter(buy_order=order, user=artist, suscripcion=plan, fulfilled_at__isnull=True).exists())
            return {'url': self.live_server_url + '/__ddpb62_fake_gateway__/', 'token': token}
        def authorized(received):
            self.assertEqual(received, token)
            order = WebpayTransaction.objects.get(webpay_token=token)
            return {'response_code': 0, 'status': 'AUTHORIZED', 'buy_order': order.buy_order, 'session_id': order.session_id, 'amount': 15000}
        provider.create.side_effect = create
        provider.commit.side_effect = authorized
        provider.status.side_effect = authorized
        root = Path(__file__).resolve().parent.parent
        cfg = {'origin': self.live_server_url, 'cookie': settings.SESSION_COOKIE_NAME,
               'artistSession': artist_session, 'producerSession': producer_session,
               'artistId': artist.pk, 'producerId': producer.pk, 'planId': plan.pk,
               'producerUsername': producer.username, 'artistUsername': artist.username,
               'returnPath': reverse('exito'), 'token': token, 'title': plan.detalle}
        with override_settings(FRONTEND_URL=self.live_server_url), \
             patch('app.api_shim._webpay_tx', return_value=provider), \
             patch('app.webpay_reconciliation._new_transaction', return_value=provider), \
             patch('app.subscription_recovery_api._new_transaction', return_value=provider):
            result = subprocess.run(['node', 'tests/ddpb62LiveCheckout.browser.mjs'],
                                    cwd=root / 'frontend/client', input=json.dumps(cfg),
                                    text=True, encoding='utf-8', errors='replace', timeout=180,
                                    capture_output=True)
            print(result.stdout, end='')
            if result.returncode:
                self.fail('Integrated browser failed:\n' + result.stderr[-5000:])
        order = WebpayTransaction.objects.get(user=artist, suscripcion=plan)
        self.assertEqual(order.amount, 15000)
        self.assertEqual(order.status, WebpayTransaction.ESTADO_AUTORIZADO)
        self.assertIsNotNone(order.fulfilled_at)
        self.assertEqual(order.suscripcion_snapshot['detalle'], 'DDPB62 Plan Integral')
        self.assertEqual(order.suscripcion_duracion_cantidad, 1)
        self.assertTrue(profile.sus.filter(pk=plan.pk).exists())
        provider.create.assert_called_once()
        provider.commit.assert_called_once_with(token)
        print('PASS: PostgreSQL verified; one create and one simulated commit; membership fulfilled.')
