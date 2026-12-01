"""Register contractual obligations; never move money."""
import hashlib
import json
import re

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from .auth_backends import BeatsCloudModelBackend
from .models import (SubscriptionReport, SubscriptionBreachDecision,
                     SubscriptionBreachResolution, SubscriptionPenaltyPolicyAcceptance,
                     WebpayTransaction, Usuario)


def historical_terms(payment, producer_id):
    snapshot = payment.suscripcion_snapshot
    evidence = snapshot.get("penalty_policy") if isinstance(snapshot, dict) else None
    keys = {"version", "text", "fine_amount_clp", "currency", "refund_percent",
            "digest", "acceptance_id", "producer_id", "accepted_at"}
    if not isinstance(evidence, dict) or set(evidence) != keys:
        raise ValidationError("Contrato sin evidencia comercial verificable.")
    version, text, fine = (evidence[k] for k in ("version", "text", "fine_amount_clp"))
    if (not isinstance(version, str) or not re.fullmatch(r"[A-Za-z0-9._-]{1,80}", version)
        or not isinstance(text, str) or text != text.strip() or not 20 <= len(text) <= 10000
        or chr(0) in text or type(fine) is not int or not 1 <= fine <= 99999999
        or evidence["currency"] != "CLP" or type(evidence["refund_percent"]) is not int
        or evidence["refund_percent"] != 100 or type(evidence["producer_id"]) is not int
        or evidence["producer_id"] != producer_id
        or type(evidence["acceptance_id"]) is not int or not 1 <= evidence["acceptance_id"] <= 9223372036854775807):
        raise ValidationError("Evidencia comercial invalida.")
    terms = {k: evidence[k] for k in ("version", "text", "fine_amount_clp", "currency", "refund_percent")}
    try:
        digest = hashlib.sha256(json.dumps(terms, sort_keys=True, ensure_ascii=False,
                                          separators=(",", ":")).encode("utf-8")).hexdigest()
    except UnicodeError:
        raise ValidationError("Evidencia comercial invalida.") from None
    row = SubscriptionPenaltyPolicyAcceptance.objects.filter(pk=evidence["acceptance_id"],
                                                               producer_id=producer_id).first()
    if (row is None or row.version != version or row.policy_text != text
        or row.fine_amount_clp != fine or row.digest != digest or evidence["digest"] != digest
        or evidence["accepted_at"] != row.accepted_at.isoformat()
        or row.accepted_at > payment.timestamp):
        raise ValidationError("Aceptacion historica no coincide con el contrato.")
    artist_acceptance = snapshot.get("artist_policy_acceptance")
    if (not isinstance(artist_acceptance, dict)
        or set(artist_acceptance) != {"buyer_id", "digest", "version", "accepted_at"}
        or type(artist_acceptance["buyer_id"]) is not int
        or artist_acceptance["buyer_id"] != payment.user_id
        or artist_acceptance["digest"] != digest
        or artist_acceptance["version"] != version
        or not isinstance(artist_acceptance["accepted_at"], str)):
        raise ValidationError("Falta aceptacion verificable del artista.")
    try:
        accepted_at = parse_datetime(artist_acceptance["accepted_at"])
        if (accepted_at is None or not timezone.is_aware(accepted_at)
            or not row.accepted_at <= accepted_at <= payment.timestamp):
            raise ValueError("Fecha inconsistente")
    except (ValueError, TypeError, OverflowError):
        raise ValidationError("Fecha de aceptacion del artista invalida.") from None
    return fine, f"{version}:{digest}"


@transaction.atomic
def register_breach_obligations(*, report_id, approver_id):
    """Explicit approval, one resolution per payment. No provider calls."""
    actor = User.objects.filter(pk=approver_id, is_staff=True, is_superuser=True,
                                is_active=True).first()
    if actor is None or not BeatsCloudModelBackend().user_can_authenticate(actor):
        raise ValidationError("Administrador no autorizado.")
    report = (SubscriptionReport.objects.select_for_update(of=("self",))
              .filter(pk=report_id).first())
    if report is None or actor.pk in (report.artist.user_id, report.producer.user_id):
        raise ValidationError("Reporte no disponible o conflicto de interes.")
    if report.payment_order_id is not None:
        raise ValidationError("Las obligaciones PayPal requieren su propio servicio economico.")
    decision = SubscriptionBreachDecision.objects.filter(report=report).first()
    if (report.status != SubscriptionReport.Status.RESOLVED or decision is None
        or decision.decided_by_id != report.reviewed_by_id or report.reviewed_at is None
        or not 20 <= len(report.resolution.strip()) <= 2000
        or not 20 <= len(decision.defense_review_note.strip()) <= 2000):
        raise ValidationError("Falta confirmacion administrativa verificable.")
    payment = WebpayTransaction.objects.select_for_update(of=("self",)).get(pk=report.payment_id)
    if (payment.suscripcion_id != report.subscription_id or payment.user_id != report.artist.user_id
        or report.subscription.user_id != report.producer_id
        or report.artist.tipo_usu != Usuario.ARTISTA or report.producer.tipo_usu != Usuario.PRODUCTOR):
        raise ValidationError("Las partes del contrato no coinciden.")
    existing = SubscriptionBreachResolution.objects.filter(payment=payment).first()
    if existing is not None and existing.report_id != report.pk:
        raise ValidationError("El pago ya tiene una resolucion economica.")
    fine, reference = historical_terms(payment, report.producer_id)
    if (payment.amount <= 0 or payment.amount != int(payment.amount)
        or payment.amount > 99999999):
        raise ValidationError("Importe original CLP invalido.")
    if existing is not None:
        if (existing.fine_amount_clp != fine or existing.refund_amount_clp != payment.amount
            or existing.policy_reference != reference):
            raise ValidationError("Resolucion existente requiere revision.")
        return existing, False
    if (payment.status != WebpayTransaction.ESTADO_AUTORIZADO or payment.archived_for_review
        or payment.fulfilled_at is None or payment.fulfilled_at > timezone.now()
        or payment.fulfilled_at < payment.timestamp or not payment.webpay_token):
        raise ValidationError("Pago no habilitado para gestion economica.")
    row = SubscriptionBreachResolution(report=report, payment=payment, approved_by=actor,
                                       policy_reference=reference, fine_amount_clp=fine,
                                       refund_amount_clp=int(payment.amount))
    row.full_clean()
    row.save(force_insert=True)
    return row, True
