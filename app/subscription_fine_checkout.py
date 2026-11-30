"""Fine checkout with explicitly separated TEST and LIVE entry points."""
from dataclasses import dataclass, field
from secrets import token_hex
from urllib.parse import urlsplit

from django.conf import settings
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, transaction
from django.utils import timezone
from transbank.common.integration_type import IntegrationType

from .auth_backends import BeatsCloudModelBackend
from .models import (
    SubscriptionBreachDecision, SubscriptionBreachResolution,
    SubscriptionFinePayment, SubscriptionReport, Usuario, WebpayTransaction,
)
from .subscription_breach_obligations import historical_terms
from .webpay_payment_origin import matches_payment_origin
from .webpay_reconciliation import _new_transaction

Status = SubscriptionFinePayment.Status
TEST_PAYMENT_URL = "https://webpay3gint.transbank.cl/webpayserver/initTransaction"
LIVE_PAYMENT_URL = "https://webpay3g.transbank.cl/webpayserver/initTransaction"
RETURN_PATH = "/api/subscription-fine-payments/return/"


@dataclass(frozen=True)
class FineCheckout:
    attempt_id: int
    status: str
    url: str = ""
    token: str = field(default="", repr=False)


def _enabled(expected_environment="TEST"):
    mode = settings.TRANSBANK_INTEGRATION_TYPE
    allowed = (
        expected_environment == "TEST" and mode == IntegrationType.TEST
        and getattr(settings, "SUBSCRIPTION_FINE_SDK_TEST_ENABLED", False) is True
    ) or (
        expected_environment == "LIVE" and mode == IntegrationType.LIVE
        and getattr(settings, "SUBSCRIPTION_FINE_SDK_LIVE_ENABLED", False) is True
        and getattr(settings, "SUBSCRIPTION_FINE_LIVE_APPROVED", False) is True
    )
    if getattr(settings, "SUBSCRIPTION_FINE_PROCESSING_ENABLED", False) is not True or not allowed:
        raise ValidationError("Penalizaciones no habilitadas para este entorno.")
    if connection.in_atomic_block or not connection.get_autocommit():
        raise ValidationError("Se requiere una transaccion independiente.")
    if expected_environment == "LIVE":
        from .webpay_payment_origin import current_payment_origin
        try:
            environment, fingerprint = current_payment_origin()
        except ValueError:
            raise ValidationError("Comercio LIVE no configurado.") from None
        if environment != "LIVE" or not fingerprint:
            raise ValidationError("Comercio LIVE no configurado.")


def _payment_url(environment):
    if environment == "TEST":
        return TEST_PAYMENT_URL
    if environment == "LIVE":
        return LIVE_PAYMENT_URL
    raise ValidationError("Entorno no disponible.")


def _matches_payment_url(value, environment):
    canonical = _payment_url(environment)
    return value in (canonical, canonical.replace(".cl/", ".cl:443/"))


def _live_return_url():
    origin = getattr(settings, "FRONTEND_URL", "")
    if not isinstance(origin, str) or not origin.startswith("https://"):
        raise ValidationError("Retorno LIVE requiere HTTPS.")
    try:
        parsed = urlsplit(origin)
        if parsed.path not in ("", "/") or parsed.query or parsed.fragment:
            raise ValueError()
        if parsed.hostname in ("localhost", "127.0.0.1", "::1"):
            raise ValueError()
    except ValueError:
        raise ValidationError("Origen LIVE invalido.") from None
    value = origin.rstrip("/") + RETURN_PATH
    _validate_return_url(value)
    return value


def _validate_return_url(value):
    # Internal caller must construct this from a trusted server origin, not POST data.
    try:
        if not isinstance(value, str) or len(value) > 256 or any(c.isspace() for c in value):
            raise ValueError()
        url = urlsplit(value)
        if (url.path != RETURN_PATH or not url.hostname or url.username or url.password
            or url.query or url.fragment or url.scheme not in ("http", "https")
            or (url.scheme == "http" and url.hostname not in ("localhost", "127.0.0.1", "::1"))):
            raise ValueError()
        # Also reject malformed ports.
        _ = url.port
    except (ValueError, TypeError):
        raise ValidationError("URL de retorno no valida.") from None


def _origin_matches(payment):
    try:
        return matches_payment_origin(payment)
    except ValueError:
        return False


@transaction.atomic(durable=True)
def _reserve(resolution_id, payer_id, expected_environment):
    account = User.objects.select_for_update(no_key=True).filter(pk=payer_id, is_active=True).first()
    if account is None or not BeatsCloudModelBackend().user_can_authenticate(account):
        raise ValidationError("Penalizacion no disponible.")
    producer = Usuario.objects.select_for_update(of=("self",)).filter(
        user_id=payer_id, tipo_usu=Usuario.PRODUCTOR, cuenta_cerrada_en__isnull=True,
    ).first()
    if producer is None:
        raise ValidationError("Penalizacion no disponible.")
    report_id = SubscriptionBreachResolution.objects.filter(
        pk=resolution_id, report__producer_id=producer.pk,
    ).values_list("report_id", flat=True).first()
    if report_id is None:
        raise ValidationError("Penalizacion no disponible.")
    report = SubscriptionReport.objects.select_for_update(of=("self",)).get(pk=report_id)
    original = WebpayTransaction.objects.select_for_update(of=("self",)).get(pk=report.payment_id)
    row = SubscriptionBreachResolution.objects.select_for_update().get(pk=resolution_id)
    decision = SubscriptionBreachDecision.objects.filter(report=report).first()
    if (row.report_id != report.pk or row.payment_id != original.pk
        or report.producer_id != producer.pk or report.artist.tipo_usu != Usuario.ARTISTA
        or report.status != SubscriptionReport.Status.RESOLVED or decision is None
        or decision.decided_by_id != report.reviewed_by_id or report.reviewed_at is None
        or decision.decided_by_id in (payer_id, report.artist.user_id)
        or row.approved_by_id in (payer_id, report.artist.user_id)
        or not 20 <= len(report.resolution.strip()) <= 2000
        or not 20 <= len(decision.defense_review_note.strip()) <= 2000
        or original.user_id != report.artist.user_id
        or original.suscripcion_id != report.subscription_id
        or report.subscription.user_id != producer.pk
        or original.status != WebpayTransaction.ESTADO_AUTORIZADO
        or original.archived_for_review or not original.webpay_token
        or not original.fulfilled_at or not original.timestamp <= original.fulfilled_at <= timezone.now()
        or original.amount != row.refund_amount_clp
        or original.payment_environment != expected_environment
        or not _origin_matches(original)):
        raise ValidationError("Penalizacion requiere revision contractual.")
    fine, reference = historical_terms(original, producer.pk)
    if row.fine_amount_clp != fine or row.policy_reference != reference:
        raise ValidationError("Penalizacion requiere revision contractual.")
    existing = SubscriptionFinePayment.objects.filter(resolution=row).exclude(status=Status.CANCELLED).first()
    if existing is not None:
        if existing.payer_id != payer_id:
            raise ValidationError("Penalizacion no disponible.")
        return existing, False
    if row.fine_status != SubscriptionBreachResolution.FineStatus.PENDING or row.fine_reference or row.fine_confirmed_at:
        raise ValidationError("Penalizacion no disponible.")
    attempt = SubscriptionFinePayment(
        resolution=row, payer=account, amount_clp=fine,
        payment_environment=original.payment_environment,
        payment_merchant_fingerprint=original.payment_merchant_fingerprint,
        buy_order="fine-" + token_hex(10), session_id=token_hex(16),
    )
    attempt.full_clean()
    attempt.save(force_insert=True)
    return attempt, True


@transaction.atomic(durable=True)
def _finish(attempt, token=None):
    row = SubscriptionBreachResolution.objects.select_for_update().get(pk=attempt.resolution_id)
    current = SubscriptionFinePayment.objects.select_for_update().get(pk=attempt.pk)
    if current.status != Status.STARTING:
        return FineCheckout(current.pk, current.status)
    same = all(getattr(current, name) == getattr(attempt, name) for name in (
        "resolution_id", "payer_id", "amount_clp", "payment_environment",
        "payment_merchant_fingerprint", "buy_order", "session_id",
    ))
    if (not same or not _origin_matches(current) or row.fine_amount_clp != current.amount_clp
        or row.fine_status != SubscriptionBreachResolution.FineStatus.PENDING
        or row.fine_reference or row.fine_confirmed_at):
        token = None
    current.status = Status.PENDING if token else Status.REVIEW_REQUIRED
    current.webpay_token = token
    current.save(update_fields=["status", "webpay_token", "updated_at"])
    if token is None and row.fine_status == SubscriptionBreachResolution.FineStatus.PENDING:
        row.fine_status = SubscriptionBreachResolution.FineStatus.REVIEW_REQUIRED
        row.save(update_fields=["fine_status", "updated_at"])
    return FineCheckout(current.pk, current.status, _payment_url(current.payment_environment) if token else "", token or "")


def _start_fine_payment(*, resolution_id, payer_id, return_url, expected_environment):
    """Reserve durably, create once, record uncertainty. Never commit a payment."""
    _enabled(expected_environment)
    _validate_return_url(return_url)
    if expected_environment == "LIVE" and return_url != _live_return_url():
        raise ValidationError("Retorno LIVE no autorizado.")
    if type(resolution_id) is not int or resolution_id <= 0 or type(payer_id) is not int or payer_id <= 0:
        raise ValidationError("Penalizacion no disponible.")
    attempt, created = _reserve(resolution_id, payer_id, expected_environment)
    if not created:
        # Never recreate or expose an existing token through a retry.
        return FineCheckout(attempt.pk, attempt.status)
    token = None
    try:
        _enabled(expected_environment)
        if attempt.payment_environment != expected_environment or not _origin_matches(attempt):
            raise ValidationError("Origen incompatible.")
        response = _new_transaction().create(
            attempt.buy_order, attempt.session_id, attempt.amount_clp, return_url,
        )
        if isinstance(response, dict) and _matches_payment_url(response.get("url"), expected_environment):
            candidate = response.get("token")
            if (isinstance(candidate, str) and 1 <= len(candidate) <= 255
                and candidate.isascii() and all(c.isalnum() or c in "-_" for c in candidate)):
                token = candidate
    except Exception:
        # Unknown provider outcome: no retry or raw exception disclosure.
        token = None
    try:
        return _finish(attempt, token)
    except IntegrityError:
        # E.g. duplicate provider token. Keep the durable reservation blocked.
        return _finish(attempt)


def start_test_fine_payment(*, resolution_id, payer_id, return_url):
    return _start_fine_payment(resolution_id=resolution_id, payer_id=payer_id,
        return_url=return_url, expected_environment="TEST")


def start_live_fine_payment(*, resolution_id, payer_id):
    _enabled("LIVE")
    return _start_fine_payment(resolution_id=resolution_id, payer_id=payer_id,
        return_url=_live_return_url(), expected_environment="LIVE")
