"""Aceptacion privada de condiciones economicas; sin operaciones de dinero."""
import hashlib
import json
import re

from django.conf import settings
from django.contrib.auth.models import User
from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods

from .models import (
    SubscriptionPenaltyPolicyAcceptance, SubscriptionPenaltyPolicyVersion, Usuario,
)


def current_policy():
    """Sin configuracion comercial valida, no habilitar aceptaciones."""
    value = getattr(settings, "SUBSCRIPTION_PENALTY_POLICY", None)
    if not isinstance(value, dict) or set(value) != {"version", "text", "fine_amount_clp"}:
        return None
    version, text, fine = value["version"], value["text"], value["fine_amount_clp"]
    if not isinstance(version, str) or not re.fullmatch(r"[A-Za-z0-9._-]{1,80}", version):
        return None
    if not isinstance(text, str) or not 20 <= len(text.strip()) <= 10000 or chr(0) in text:
        return None
    if type(fine) is not int or not 1 <= fine <= 99999999:
        return None
    terms = {"version": version, "text": text.strip(), "fine_amount_clp": fine,
             "currency": "CLP", "refund_percent": 100}
    try:
        canonical = json.dumps(terms, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    except UnicodeError:
        return None
    return {**terms, "digest": hashlib.sha256(canonical).hexdigest()}


def _error(detail, status=400):
    return JsonResponse({"detail": detail}, status=status)


def _producer(user_id):
    return Usuario.objects.filter(user_id=user_id, user__is_active=True,
                                  tipo_usu=Usuario.PRODUCTOR, cuenta_cerrada_en__isnull=True)


def _matches(acceptance, policy):
    return bool(acceptance and acceptance.digest == policy["digest"]
                and acceptance.policy_text == policy["text"]
                and acceptance.fine_amount_clp == policy["fine_amount_clp"])


def _version_conflict(policy):
    if policy is None:
        return False
    version = SubscriptionPenaltyPolicyVersion.objects.filter(
        pk=policy["version"],
    ).first()
    return version is not None and not _matches(version, policy)


def _response(user_id, policy, acceptance=None, status=200):
    conflict = _version_conflict(policy)
    matching = bool(policy and not conflict and _matches(acceptance, policy))
    return JsonResponse({"owner_id": str(user_id), "enabled": policy is not None,
                         "policy": policy, "accepted": matching,
                         "version_conflict": bool(conflict or (policy and acceptance and not matching)),
                         "accepted_at": acceptance.accepted_at.isoformat() if matching else None}, status=status)


@never_cache
@require_http_methods(["GET", "POST"])
@csrf_protect
def subscription_penalty_policy_api(request):
    if not request.user.is_authenticated:
        return _error("Autenticacion requerida.", 401)
    if request.headers.get("X-Report-Owner") != str(request.user.pk):
        return _error("La identidad de la sesion no coincide.", 409)
    producer = _producer(request.user.pk).first()
    if producer is None:
        return _error("Solo los productores pueden aceptar estas condiciones.", 403)
    policy = current_policy()
    if request.method == "GET":
        acceptance = None if not policy else SubscriptionPenaltyPolicyAcceptance.objects.filter(producer=producer, version=policy["version"]).first()
        return _response(request.user.pk, policy, acceptance)
    if policy is None:
        return _error("Politica comercial no habilitada.", 503)
    if request.content_type != "application/json":
        return _error("Se requiere contenido JSON.", 415)
    if len(request.body) > 4096:
        return _error("Contenido demasiado extenso.", 413)
    try:
        data = json.loads(request.body.decode("utf-8"))
    except (ValueError, UnicodeError):
        return _error("JSON invalido.")
    if not isinstance(data, dict) or set(data) != {"version", "digest", "accept"} or data["accept"] is not True:
        return _error("Se requiere aceptacion expresa y condiciones exactas.")
    if data["version"] != policy["version"] or data["digest"] != policy["digest"]:
        return _error("Las condiciones cambiaron. Revisalas nuevamente.", 409)
    with transaction.atomic():
        account = User.objects.select_for_update(no_key=True).filter(pk=request.user.pk, is_active=True).first()
        if account is None:
            return _error("Cuenta no disponible.", 403)
        producer = _producer(account.pk).select_for_update(of=("self",)).first()
        if producer is None:
            return _error("Cuenta no disponible.", 403)
        if current_policy() != policy:
            return _error("Las condiciones cambiaron. Revisalas nuevamente.", 409)
        if _version_conflict(policy):
            return _error("Version reutilizada con condiciones distintas. Contacta a administracion.", 409)
        previous = SubscriptionPenaltyPolicyAcceptance.objects.filter(producer=producer, version=policy["version"]).first()
        if previous is not None:
            if not _matches(previous, policy):
                return _error("Version reutilizada con condiciones distintas. Contacta a administracion.", 409)
            return _response(account.pk, policy, previous)
        try:
            with transaction.atomic():
                acceptance = SubscriptionPenaltyPolicyAcceptance.objects.create(
                    producer=producer, version=policy["version"], digest=policy["digest"],
                    policy_text=policy["text"], fine_amount_clp=policy["fine_amount_clp"],
                )
        except IntegrityError:
            # The database arbitrates concurrent first acceptances.
            if _version_conflict(policy):
                return _error("Version reutilizada con condiciones distintas. Contacta a administracion.", 409)
            raise
        return _response(account.pk, policy, acceptance, status=201)


def accepted_policy_for_contract(producer_id):
    """Return server-owned evidence for a new contract, or None if disabled."""
    policy = current_policy()
    if policy is None:
        # A missing setting is an intentional disabled state. Reject malformed
        # non-null configurations rather than silently dropping protection.
        if getattr(settings, "SUBSCRIPTION_PENALTY_POLICY", None) is not None:
            raise ValueError("Politica comercial invalida.")
        return None
    if _version_conflict(policy):
        raise ValueError("Version contractual incompatible. Contacta a administracion.")
    acceptance = SubscriptionPenaltyPolicyAcceptance.objects.filter(
        producer_id=producer_id, version=policy["version"],
    ).first()
    if not _matches(acceptance, policy):
        raise ValueError("El productor debe aceptar las condiciones vigentes.")
    return {**policy, "acceptance_id": acceptance.pk,
            "producer_id": producer_id,
            "accepted_at": acceptance.accepted_at.isoformat()}
