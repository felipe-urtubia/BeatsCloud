"""Webpay refund adapter: TEST only, no exposed endpoint or live refunds."""
from django.conf import settings
from django.core.exceptions import ValidationError
from transbank.common.integration_type import IntegrationType

from .subscription_refunds import process_refund, reconcile_refund
from .webpay_reconciliation import _new_transaction


def _guard():
    if getattr(settings, "SUBSCRIPTION_REFUND_PROCESSING_ENABLED", False) is not True:
        raise ValidationError("Procesamiento de devoluciones deshabilitado.")
    if getattr(settings, "SUBSCRIPTION_REFUND_SDK_TEST_ENABLED", False) is not True:
        raise ValidationError("Adaptador Webpay TEST deshabilitado.")
    if settings.TRANSBANK_INTEGRATION_TYPE != IntegrationType.TEST:
        raise ValidationError("El adaptador de devoluciones admite solo TEST.")


class TestWebpayRefundGateway:
    """Lazy creation: no provider operation before the state machine claims it."""

    def __init__(self):
        _guard()
        self._transaction = None

    def _client(self):
        _guard()
        if self._transaction is None:
            self._transaction = _new_transaction()
        return self._transaction

    def status(self, token):
        if not isinstance(token, str) or not token.strip():
            raise ValidationError("Token de pago no valido.")
        return self._client().status(token)

    def refund(self, token, amount):
        if not isinstance(token, str) or not token.strip():
            raise ValidationError("Token de pago no valido.")
        if type(amount) is not int or amount <= 0:
            raise ValidationError("Monto CLP no valido.")
        return self._client().refund(token, amount)


def process_webpay_test_refund(*, resolution_id, actor_id):
    """Trusted server caller only; the service checks permissions and claims."""
    return process_refund(resolution_id=resolution_id, actor_id=actor_id,
                          gateway=TestWebpayRefundGateway())


def reconcile_webpay_test_refund(*, resolution_id, actor_id):
    """Query only; does not repeat a refund."""
    return reconcile_refund(resolution_id=resolution_id, actor_id=actor_id,
                            gateway=TestWebpayRefundGateway())
