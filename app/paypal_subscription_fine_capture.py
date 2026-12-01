"""Internal capture orchestration for fine orders. Trusted simulated gateway only.
No HTTP adapter or public endpoint is supplied by this module.
"""
import re
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone
from .models import PayPalSubscriptionFineOrder, PayPalSubscriptionFineCapture
from .paypal_subscription_fine_order import _enabled as _order_enabled, _claim as _order_claim


def _enabled():
    _order_enabled()
    if getattr(settings, "PAYPAL_SUBSCRIPTION_FINE_CAPTURE_ENABLED", False) is not True:
        raise ValidationError("Captura de multa PayPal deshabilitada.")


def _context(order_id, payer_id):
    if any(type(v) is not int or not 1 <= v <= 9223372036854775807 for v in (order_id, payer_id)):
        raise ValidationError("Operacion no disponible.")
    # The existing order claim revalidates the owner and original contract. Only call
    # it for an existing immutable order; it cannot create another order for this intent.
    seed = PayPalSubscriptionFineOrder.objects.filter(pk=order_id, intent__reservation__payer_id=payer_id).first()
    if seed is None:
        raise ValidationError("Operacion no disponible.")
    row, new_terms = _order_claim(seed.intent_id, payer_id)
    if new_terms is not None or row.pk != seed.pk or row.status != "PENDING" or not row.provider_reference:
        raise ValidationError("Orden no habilitada para captura.")
    intent = row.intent
    reservation = intent.reservation
    original = reservation.obligation.order.commercial_fulfilled_attempt
    terms = dict(provider_reference=row.provider_reference,
                 custom_id="fine-" + reservation.request_id.hex,
                 amount_minor=intent.amount_minor, currency="USD",
                 merchant_fingerprint=original.merchant_fingerprint, environment="LIVE")
    return row, terms, "capf-" + reservation.request_id.hex


def _identity(response, terms):
    return (isinstance(response, dict) and type(response.get("amount_minor")) is int
            and all(response.get(k) == v for k, v in terms.items()))


def _approved(response, terms):
    return (_identity(response, terms) and response.get("status") == "APPROVED"
            and response.get("captures") == [])


def _verified(response, terms):
    if not _identity(response, terms) or response.get("status") != "COMPLETED":
        return None
    captures = response.get("captures")
    if not isinstance(captures, list) or len(captures) != 1 or not isinstance(captures[0], dict):
        return None
    capture = captures[0]
    ref = capture.get("capture_reference")
    if (capture.get("status") != "COMPLETED" or capture.get("final_capture") is not True
            or type(capture.get("amount_minor")) is not int or capture["amount_minor"] != terms["amount_minor"]
            or capture.get("currency") != "USD" or capture.get("refunds") != []
            or not isinstance(ref, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", ref)):
        return None
    return ref


@transaction.atomic(durable=True)
def _claim(order_id):
    row = PayPalSubscriptionFineOrder.objects.select_for_update().get(pk=order_id)
    if row.status != "PENDING" or not row.provider_reference:
        raise ValidationError("Orden no habilitada.")
    return PayPalSubscriptionFineCapture.objects.get_or_create(order=row)


@transaction.atomic(durable=True)
def _finish(execution_id, reference):
    row = PayPalSubscriptionFineCapture.objects.select_for_update().get(pk=execution_id)
    if row.status == "CONFIRMED":
        return row
    row.status = "CONFIRMED" if reference else "REVIEW_REQUIRED"
    row.capture_reference = reference
    row.verified_at = timezone.now() if reference else None
    row.save(update_fields=["status", "capture_reference", "verified_at", "updated_at"])
    return row


def _safe_finish(row, reference):
    try:
        return _finish(row.pk, reference)
    except IntegrityError:
        return _finish(row.pk, None)


def capture_paypal_subscription_fine(*, order_id, payer_id, gateway):
    """GET approval, reserve once, then submit one capture. No implicit retry."""
    _enabled()
    order, terms, request_id = _context(order_id, payer_id)
    existing = PayPalSubscriptionFineCapture.objects.filter(order=order).first()
    if existing is not None:
        return existing
    try:
        response = gateway.lookup(**terms)
    except Exception:
        raise ValidationError("No se pudo verificar la aprobacion.") from None
    if not _approved(response, terms):
        raise ValidationError("La orden no tiene aprobacion verificable sin capturas.")
    _enabled()
    order, terms, request_id = _context(order_id, payer_id)
    row, created = _claim(order.pk)
    if not created:
        return row
    reference = None
    try:
        _enabled()
        response = gateway.capture(request_id=request_id, **terms)
        candidate = _verified(response, terms)
        if candidate:
            _enabled()
            if _verified(gateway.lookup(**terms), terms) == candidate:
                reference = candidate
    except Exception:
        pass
    return _safe_finish(row, reference)


def reconcile_paypal_subscription_fine(*, order_id, payer_id, gateway):
    """Only GET; never creates an execution or calls capture."""
    _enabled()
    order, terms, _ = _context(order_id, payer_id)
    row = PayPalSubscriptionFineCapture.objects.filter(order=order).first()
    if row is None:
        raise ValidationError("No existe una captura reservada.")
    if row.status == "CONFIRMED":
        return row
    reference = None
    try:
        reference = _verified(gateway.lookup(**terms), terms)
    except Exception:
        pass
    return _safe_finish(row, reference)
