# -*- coding: utf-8 -*-
"""
api_shim.py — Capa API REST (JSON) para BeatsCloud, escrita SOBRE la lógica de Felipe.

REGLA DE ORO: este archivo NO reescribe ninguna regla de negocio. Cada endpoint
delega en las mismas consultas/validaciones que ya viven en `app/views.py`
(HistorialCompra/HistorialVenta como prueba de propiedad, IVA 19% server-side,
Webpay create→commit→verificación, preview FFmpeg de 30 s, guardas de descarga).
Si una regla cambia en views.py, debe cambiar acá también — o mejor: extraerla
a una función compartida en app/services.py (sugerencia de refactor futuro).

Qué agrega:
  * Serialización JSON de los modelos existentes.
  * Vistas funcionales clásicas de Django (NO require djangorestframework,
    NO toca INSTALLED_APPS salvo una línea comentada opcional).
  * Endpoints espejo de lo que consume el frontend React (src/api/client.ts).

Instalación (en el repo de Felipe, mínimo invasivo):
  1. Copiar este archivo a  app/api_shim.py
  2. En app/urls.py agregar AL FINAL del urlpatterns existente:
        from django.urls import path
        from . import api_shim
        urlpatterns += api_shim.urlpatterns          # <- única línea obligatoria
     (o bien:  urlpatterns = api_shim.wrap_with_api(urlpatterns)  si además
      quieren CORS para localhost:3000 sin instalar django-cors-headers)
  3. Nada más. Las vistas HTML de Felipe siguen intactas y funcionando.

Frontend local: VITE_API_MODE=hybrid (predeterminado) con proxy Vite /api/ hacia Django.
Para demo sin backend: VITE_API_MODE=mock. Evitar un origen externo para cookies de sesion.
"""
import json
import hashlib
import hmac
import logging
import mimetypes
import random
import secrets
from io import BytesIO

from django.http.multipartparser import MultiPartParser
from django.contrib.auth.tokens import default_token_generator
from django.contrib.auth.forms import PasswordResetForm, SetPasswordForm
from django.core.exceptions import ValidationError
from django.core.mail import EmailMultiAlternatives
from django.db import transaction as db_transaction
from django.shortcuts import render  # noqa: F401 (por si se reutiliza)
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode

from django.conf import settings
from django.contrib.auth import login as auth_login
from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.models import User
from django.core.paginator import Paginator
from django.utils import timezone
from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.cache import never_cache

from transbank.webpay.webpay_plus.transaction import Transaction, WebpayOptions

from .audio_utils import generar_preview_audio
from .forms import RegistroUsuarioForm, TrackForm, UsuarioUpdateForm
from .models import (
    Comentario,
    Genero_Musical,
    HistorialCompra,
    HistorialVenta,
    Suscripcion,
    Track,
    Usuario,
    Venta,
    WebpayTransaction,
)

ANON_USER_USERNAME = "UsuarioAnonimo"  # mismo literal que app/views.py

IVA_PCT = 0.19  # regla confirmada en views.py: iva = round(precio * 0.19)


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------
def _json_body(request):
    try:
        return json.loads(request.body.decode("utf-8") or "{}")
    except (ValueError, UnicodeDecodeError):
        return {}


def _multipart_body(request):
    if request.method == "POST":
        return request.POST, request.FILES
    parser = MultiPartParser(
        request.META,
        BytesIO(request.body),
        request.upload_handlers,
    )
    return parser.parse()


def _err(message, status=400, headers=None):
    response = JsonResponse({"detail": message}, status=status)
    if headers:
        for k, v in headers.items():
            response[k] = v
    return response


def _method_not_allowed(allowed_methods):
    if isinstance(allowed_methods, (list, tuple, set)):
        allow_val = ", ".join(sorted(allowed_methods))
    else:
        allow_val = str(allowed_methods)
    return _err("Método no permitido.", status=405, headers={"Allow": allow_val})


def _media_url(field):
    if not field or not getattr(field, "name", ""):
        return None
    return field.url  # MEDIA_URL relativo -> el frontend lo absolute-iza


def _ser_user_base(u: User, include_email: bool = False):
    """django User + perfil Usuario (OneToOne) combinados, snake_case."""
    try:
        p = u.usuario
    except (Usuario.DoesNotExist, AttributeError):
        p = None

    if p is None:
        return {
            "id": u.id,
            "username": u.username,
            "first_name": u.first_name,
            "last_name": u.last_name,
            "email": u.email if include_email else "",
            "tipo_usu": None,
            "nombre_artistico": f"{u.first_name} {u.last_name}".strip() or u.username,
            "descripcion": None,
            "foto_perfil": None,
            "foto_fondo": None,
            "spotify": None,
            "youtube": None,
            "instagram": None,
        }

    return {
        "id": u.id,
        "username": u.username,
        "first_name": u.first_name,
        "last_name": u.last_name,
        "email": u.email if include_email else "",
        "tipo_usu": p.tipo_usu,  # 1=Artista, 2=Productor
        "nombre_artistico": p.nombre_artistico.strip()
        or f"{u.first_name} {u.last_name}".strip()
        or u.username,
        "descripcion": p.descripcion,
        "foto_perfil": _media_url(p.foto_perfil),
        "foto_fondo": _media_url(p.foto_fondo),
        "spotify": p.spotify,
        "youtube": p.youtube,
        "instagram": p.instagram,
    }


def ser_user_public(u: User):
    return _ser_user_base(u, include_email=False)


def ser_user_private(u: User):
    from .subscription_membership import subscription_periods

    data = _ser_user_base(u, include_email=True)
    perfil = Usuario.objects.filter(user=u).first()
    if perfil is None:
        data["liked_track_ids"] = []
        data["subscription_ids"] = []
        data["subscription_periods"] = {}
        return data

    data["liked_track_ids"] = list(
        perfil.tracks_gustados.values_list("id_track", flat=True)
    )
    periods = subscription_periods(u.pk)

    data["subscription_ids"] = sorted(
        plan_id
        for plan_id, period in periods.items()
        if period["active"]
    )
    data["subscription_periods"] = {
        str(plan_id): period
        for plan_id, period in periods.items()
    }
    return data


def ser_user(u: User):
    return ser_user_public(u)


def ser_genero(g: Genero_Musical):
    return {"id": g.id, "descripcion": g.descripcion}


def ser_track(t: Track, comprador=None):
    """Espejo del DTrack del frontend. Metadatos Fase C caen en defaults."""
    likes = t.usuarios_que_dieron_like.count()
    is_purchased = False
    if comprador is not None and comprador.is_authenticated:
        perfil = Usuario.objects.filter(user=comprador).first()
        is_purchased = bool(perfil) and (
            HistorialCompra.objects.filter(usuario=perfil, track=t).exists()
            or HistorialVenta.objects.filter(comprador=comprador, track=t).exists()
        )
    return {
        "id_track": t.id_track,
        "nombre_track": t.nombre_track,
        "precio": t.precio,
        "track": None,  # No exponer URL del original.
        "preview": f"/api/track/{t.id_track}/preview/" if t.preview else None,
        "descripcion": t.descripcion,
        "foto": (
            f"/api/track/{t.id_track}/cover/"
            if getattr(t, "r2_cover_key", "")
            else _media_url(t.foto)
        ),
        "genero": ser_genero(t.genero),
        "usuario": ser_user_public(t.usuario.user),
        "likes_count": likes,
        "is_purchased": is_purchased,
        "is_retired": bool(t.is_retired),
        "subgenre": t.subgenre,
        # Metadatos de producción almacenados en Track.
        "resource_type": getattr(t, "resource_type", "instrumental"),
        "bpm": getattr(t, "bpm", None),
        "scale_key": getattr(t, "scale_key", None),
        "mood": getattr(t, "mood", None),
        "has_stems": getattr(t, "has_stems", False),
        "has_wav": getattr(t, "has_wav", True),
        "has_midi": getattr(t, "has_midi", False),
        "allow_free_download": getattr(t, "allow_free_download", False),
        "has_watermark": getattr(t, "has_watermark", t.precio > 0),
        "duration": getattr(t, "duration", None),
    }


def ser_venta(v: Venta):
    return {
        "id": v.id,
        "detalle": v.detalle,
        "fecha": v.fecha.isoformat() if v.fecha else None,
        "precio": v.precio,
        "iva": v.iva,                       # server-side, NUNCA calcular en el SPA
        "precio_total": v.precio_total,
        "track": v.track_id,
    }


def ser_comentario(c: Comentario):
    return {
        "id": c.id,
        "usuario": ser_user_public(c.usuario),
        "track": c.track_id,
        "contenido": c.contenido,
        "fecha_creacion": c.fecha_creacion.isoformat(),
    }


def _owned_track_or_404(track_id, user):
    """Misma guarda que eliminar_track/editar_track de views.py."""
    t = Track.objects.filter(id_track=track_id).first()
    if t is None:
        return None, _err("Track no encontrado.", 404)
    if t.usuario.user_id != getattr(user, "id", None):
        return None, _err("No tienes permisos sobre este track.", 403)
    return t, None


# --------------------------------------------------------------------------
# CSRF handshake (SPA cross-origin)
# --------------------------------------------------------------------------
@ensure_csrf_cookie
def csrf_token(request):
    if request.method != "GET":
        return _method_not_allowed(["GET"])
    # Formato compatible con DRF's GetCSRFToken (el cliente lee j.detail)
    return JsonResponse({"detail": get_token(request)})


from . import account_switch_api
from .auth_throttle import reserve_attempt, clear_attempts


@never_cache
def session_view(request):
    if request.method != "GET":
        return _method_not_allowed(["GET"])
    if request.user.is_authenticated:
        return JsonResponse(ser_user_private(request.user))
    return JsonResponse(None, safe=False)


# --------------------------------------------------------------------------
# Auth — delega en las MISMAS forms de Felipe (registro con activación por correo)
# --------------------------------------------------------------------------
@never_cache
def login_api(request):
    """Igual criterio que login_view()/registro() de views.py: la cuenta queda
    inactiva hasta confirmar el correo; authenticate() ya lo refleja."""
    if request.method != "POST":
        return _method_not_allowed(["POST"])
    body = _json_body(request)
    username_for_limit = body.get("username", "")
    limit_response = reserve_attempt(request, username_for_limit)
    if limit_response is not None:
        return limit_response
    from django.contrib.auth import authenticate

    user = authenticate(
        request, username=body.get("username", ""), password=body.get("password", "")
    )
    if user is None:
        perfil = Usuario.objects.filter(user__username=body.get("username", "")).first()
        if (
            perfil
            and perfil.cuenta_cerrada_en is None
            and not perfil.user.is_active
        ):
            return _err(
                "Debes confirmar tu cuenta desde el correo de activación antes de iniciar sesión.",
                403,
            )
        return _err("Credenciales incorrectas.", 401)
    # Un login normal inicia un nuevo conjunto de cuentas autorizadas.
    # Incluso si se autentica nuevamente el mismo usuario.
    request.session.pop(account_switch_api.SESSION_KEY, None)
    auth_login(request, user)
    clear_attempts(request, username_for_limit)
    return JsonResponse(ser_user_private(user))


@never_cache
def logout_api(request):
    if request.method != "POST":
        return _method_not_allowed(["POST"])
    from django.contrib.auth import logout

    logout(request)
    return JsonResponse({"ok": True})


def activar_cuenta_api(request):
    if request.method != "POST":
        return _method_not_allowed(["POST"])

    body = _json_body(request)

    if not isinstance(body, dict):
        return _err(
            "El enlace de activación no es válido.",
            400,
        )

    uidb64 = body.get("uidb64")
    token = body.get("token")

    if not isinstance(uidb64, str) or not isinstance(token, str):
        return _err(
            "El enlace de activación no es válido.",
            400,
        )

    from .account_activation import activate_account_from_token

    if not activate_account_from_token(uidb64, token):
        return _err(
            "El enlace de activación no es válido o ha expirado.",
            400,
        )

    return JsonResponse({
        "detail": "Cuenta activada. Ya puedes iniciar sesión."
    })


def solicitar_restauracion_contrasena_api(request):
    if request.method != "POST":
        return _method_not_allowed(["POST"])
    body = _json_body(request)
    if not isinstance(body, dict):
        return _err("Ingresa un correo electrónico válido.", 400)
    email = body.get("email")
    if not isinstance(email, str):
        return _err("Ingresa un correo electrónico válido.", 400)

    from .account_password_reset import BeatsCloudPasswordResetForm

    form = BeatsCloudPasswordResetForm(
        {"email": email.strip()}
    )
    if not form.is_valid():
        return JsonResponse(
            {"detail": "Ingresa un correo electrónico válido.", "errors": {
                key: [str(message) for message in messages]
                for key, messages in form.errors.items()
            }},
            status=400,
        )

    has_recoverable_account = any(form.get_users(email.strip()))
    try:
        form.save(
            request=request,
            use_https=request.is_secure(),
            from_email=settings.DEFAULT_FROM_EMAIL,
            email_template_name="emails/password_reset_api.txt",
            html_email_template_name="emails/password_reset_api.html",
            subject_template_name="emails/password_reset_api_subject.txt",
            extra_email_context={"frontend_url": settings.FRONTEND_URL},
        )
    except Exception:
        logging.getLogger(__name__).exception("Error enviando correo para restablecer contraseña")
        return _err(
            "No pudimos enviar el enlace de recuperación. Inténtalo nuevamente más tarde.",
            503,
        )

    if not has_recoverable_account:
        return JsonResponse({
            "detail": "No encontramos una cuenta activa asociada a ese correo."
        })
    return JsonResponse({
        "detail": "Te enviamos un enlace para restablecer la contraseña. Revisa tu correo."
    })


def confirmar_restauracion_contrasena_api(request):
    if request.method != "POST":
        return _method_not_allowed(["POST"])
    body = _json_body(request)
    if not isinstance(body, dict):
        return _err("El enlace de recuperación no es válido o expiró.", 400)

    uidb64 = body.get("uidb64")
    token = body.get("token")
    if not isinstance(uidb64, str) or not isinstance(token, str):
        return _err("El enlace de recuperación no es válido o expiró.", 400)
    from django.db import transaction

    with transaction.atomic():
        try:
            user_id = force_str(urlsafe_base64_decode(uidb64))
            user = User.objects.select_for_update().filter(
                pk=user_id,
                is_active=True,
            ).first()
        except (TypeError, ValueError, OverflowError, UnicodeDecodeError):
            user = None

        if (
            user is None
            or not user.has_usable_password()
            or Usuario.objects.filter(
                user_id=user.pk,
                cuenta_cerrada_en__isnull=False,
            ).exists()
            or not default_token_generator.check_token(user, token)
        ):
            return _err("El enlace de recuperación no es válido o expiró.", 400)

        new_password = body.get("new_password1")
        if isinstance(new_password, str) and user.check_password(new_password):
            message = "La nueva contraseña no puede ser igual a la contraseña actual."
            return JsonResponse(
                {
                    "detail": message,
                    "errors": {"new_password1": [message]},
                },
                status=400,
            )

        form = SetPasswordForm(user, data={
            "new_password1": new_password or "",
            "new_password2": body.get("new_password2", ""),
        })
        if not form.is_valid():
            localized_errors = {
                key: [
                    str(message).replace(
                        "The password is too similar to the first name.",
                        "La contraseña es demasiado similar al nombre.",
                    )
                    for message in messages
                ]
                for key, messages in form.errors.items()
            }
            validation_messages = [
                message
                for messages in localized_errors.values()
                for message in messages
            ]
            return JsonResponse(
                {
                    "detail": " ".join(validation_messages) or "Revisa la contraseña ingresada.",
                    "errors": localized_errors,
                },
                status=400,
            )

        form.save()
        return JsonResponse({"detail": "Tu contraseña se actualizó. Ya puedes iniciar sesión."})


def registro_api(request):
    """Espejo JSON EXACTO de registro() (views.py l.532): misma RegistroUsuarioForm,
    transacción atómica, cuenta inactiva, perfil Usuario y correo de activación."""
    if request.method != "POST":
        return _method_not_allowed(["POST"])

    from .turnstile_verification import (
        registration_turnstile_required,
        verify_registration_turnstile,
    )

    if registration_turnstile_required():
        token = request.POST.get("cf-turnstile-response", "")

        if not verify_registration_turnstile(token):
            return _err(
                "No pudimos completar la verificacion de seguridad. "
                "Intenta nuevamente.",
                403,
            )

    form = RegistroUsuarioForm(request.POST, request.FILES)
    if not form.is_valid():
        return JsonResponse(
            {"detail": "Datos inválidos.", "errors": form.errors_json if hasattr(form, "errors_json") else {k: [str(m) for m in v] for k, v in form.errors.items()}},
            status=400,
        )
    try:
        with db_transaction.atomic():
            user = form.save(commit=False)
            user.email = form.cleaned_data["email"].strip().lower()
            user.is_active = False
            user.save()

            Usuario.objects.create(
                user=user,
                tipo_usu=form.cleaned_data["tipo_usu"],
                nombre_artistico=form.cleaned_data["nombre_artistico"].strip(),
                foto_perfil=request.FILES.get("foto_perfil"),
                foto_fondo=request.FILES.get("foto_fondo"),
            )

            uid = urlsafe_base64_encode(force_bytes(user.pk))
            token = default_token_generator.make_token(user)
            activation_url = (
                f"{settings.FRONTEND_URL}/activar/{uid}/{token}/"
            )

            html_content = render_to_string(
                "emails/confirmar_cuenta.html",
                {"usuario": user, "activation_url": activation_url},
            )
            text_content = (
                f"Hola {user.first_name or user.username},\n\n"
                "¡Bienvenido a BeatsCloud!\n\n"
                "Gracias por crear tu cuenta. Para confirmar tu correo y activar "
                "tu cuenta, abre el siguiente enlace:\n\n"
                f"{activation_url}\n\n"
                "Si tú no creaste esta cuenta, puedes ignorar este mensaje.\n\n"
                "Equipo BeatsCloud"
            )
            email = EmailMultiAlternatives(
                subject="Confirma tu cuenta | BeatsCloud",
                body=text_content,
                from_email=settings.DEFAULT_FROM_EMAIL,
                to=[user.email],
            )
            email.attach_alternative(html_content, "text/html")
            email.send(fail_silently=False)
    except Exception:
        return _err(
            "No pudimos enviar el correo de confirmación. "
            "Inténtalo nuevamente más tarde.", 500,
        )
    return JsonResponse(
        {"detail": "Registro exitoso. Revisa tu correo para activar la cuenta."},
        status=201,
    )


# --------------------------------------------------------------------------
# Catálogo — mismo queryset/paginación/filtros que catalogo() de views.py
# --------------------------------------------------------------------------
def catalogo_api(request):
    from .r2_visibility import only_ready_tracks

    if request.method != "GET":
        return _method_not_allowed(["GET"])
    tracks = Track.objects.select_related("usuario__user", "genero").exclude(
        usuario__user__username=ANON_USER_USERNAME,
    )
    tracks = only_ready_tracks(tracks).filter(is_retired=False)

    from django.core.exceptions import ValidationError
    from .catalog_filters import (
        apply_catalog_filters,
        catalog_page_size,
    )

    try:
        page_size = catalog_page_size(request.GET)
        tracks = apply_catalog_filters(tracks, request.GET)

    except ValidationError as exc:
        return _err("; ".join(exc.messages), 400)

    paginator = Paginator(tracks, page_size)

    page_obj = paginator.get_page(
        request.GET.get("page", 1) or 1
    )

    comprados = []
    if request.user.is_authenticated:
        perfil = Usuario.objects.filter(user=request.user).first()
        if perfil:
            comprados = list(
                HistorialCompra.objects.filter(usuario=perfil).values_list(
                    "track_id", flat=True
                )
            ) + list(
                HistorialVenta.objects.filter(comprador=request.user).values_list(
                    "track_id", flat=True
                )
            )

    return JsonResponse(
        {
            "tracks": [ser_track(t, request.user) for t in page_obj],
            "total_resultados": paginator.count,
            "pagina_actual": page_obj.number,
            "total_paginas": paginator.num_pages,
            "page_size": page_size,
            "tracks_comprados": sorted(set(comprados)),
            "generos": [ser_genero(g) for g in Genero_Musical.objects.all()],
        }
    )


def track_detail_api(request, track_id):
    from .r2_visibility import is_media_ready

    """GET detalle; PATCH/PUT delega en update (misma ruta, como REST estándar)."""
    if request.method in ("PATCH", "PUT"):
        return track_update_api(request, track_id)
    if request.method != "GET":
        return _method_not_allowed(["GET", "PATCH", "PUT"])
    t = Track.objects.select_related("usuario__user", "genero").filter(
        id_track=track_id
    ).first()
    if t is None or not is_media_ready(t):
        return _err("Track no encontrado.", 404)
    # Retirado: acceso solo para propietario o comprador.
    if t.is_retired and not _puede_escuchar_completo(request, t):
        return _err("Track no encontrado.", 404)

    return JsonResponse(ser_track(t, request.user))


# --------------------------------------------------------------------------
# Audio protegido — mismas reglas que reproducir_track()/descargar_track():
#   preview: abierto a anónimos (mp3 30s generado con FFmpeg)
#   full/descarga: dueño o comprador (HistorialCompra ∪ HistorialVenta)
# --------------------------------------------------------------------------
def _puede_escuchar_completo(request, track):
    if not request.user.is_authenticated:
        return False
    if track.usuario.user_id == request.user.id:
        return True
    perfil = Usuario.objects.filter(user=request.user).first()
    if perfil is None:
        return False
    return (
        HistorialCompra.objects.filter(usuario=perfil, track=track).exists()
        or HistorialVenta.objects.filter(comprador=request.user, track=track).exists()
    )


def preview_stream_api(request, track_id):
    from .r2_visibility import is_media_ready

    if request.method != "GET":
        return _method_not_allowed(["GET"])
    from django.http import FileResponse, Http404

    track = Track.objects.filter(id_track=track_id).first()
    if track is None or not is_media_ready(track) or not track.preview:
        raise Http404("Este track todavía no tiene una vista previa disponible.")
    # No publicar previews de tracks retirados.
    if track.is_retired and not _puede_escuchar_completo(request, track):
        raise Http404("Track no encontrado.")

    if getattr(track, "storage_backend", "local") == "r2":
        from app.r2_preview_delivery import r2_preview_response
        return r2_preview_response(track)

    archivo = track.preview.open("rb")
    content_type, _ = mimetypes.guess_type(track.preview.name)
    response = FileResponse(archivo, content_type=content_type or "audio/mpeg")
    response["Accept-Ranges"] = "bytes"  # scrubbing del <audio> de React
    return response


def full_stream_api(request, track_id):
    from .r2_visibility import is_media_ready

    if request.method != "GET":
        return _method_not_allowed(["GET"])
    from django.http import FileResponse, HttpResponseForbidden, Http404

    track = Track.objects.filter(id_track=track_id).first()
    if track is None or not is_media_ready(track):
        raise Http404()
    if not _puede_escuchar_completo(request, track):
        return HttpResponseForbidden(
            "Debes comprar este track para escuchar el audio completo."
        )
    if getattr(track, "storage_backend", "local") == "r2":
        from .r2_audio_bridge import serve_private_r2_audio
        return serve_private_r2_audio(
            request,
            track,
            as_attachment=False
        )
    if not track.track:
        raise Http404("El archivo de audio no está disponible.")
    from .track_audio_range import serve_local_track_audio
    return serve_local_track_audio(request, track)


def download_api(request, track_id):
    from .r2_visibility import is_media_ready

    if request.method != "GET":
        return _method_not_allowed(["GET"])
    from django.http import FileResponse, HttpResponseForbidden, Http404

    if not request.user.is_authenticated:
        return HttpResponseForbidden("Inicia sesión para descargar.")
    track = Track.objects.filter(id_track=track_id).first()
    if track is None or not is_media_ready(track):
        raise Http404()
    if not _puede_escuchar_completo(request, track):
        return HttpResponseForbidden(
            "Debes comprar este track antes de poder descargarlo."
        )
    if getattr(track, "storage_backend", "local") == "r2":
        from .r2_audio_bridge import presign_private_r2_audio_download
        return presign_private_r2_audio_download(request, track)
    if not track.track:
        raise Http404("El archivo de este track no está disponible.")
    nombre = track.track.name.rsplit("/", 1)[-1]
    return FileResponse(
        track.track.open("rb"), as_attachment=True, filename=nombre
    )


# --------------------------------------------------------------------------
# Carrito — misma tabla Venta(completada=False), mismo IVA server-side,
# mismos bloqueos anti-recompra/anti-duplicado de agregar_al_carrito()
# --------------------------------------------------------------------------
def cart_list_api(request):
    if request.method != "GET":
        return _method_not_allowed(["GET"])
    if not request.user.is_authenticated:
        return _err("Autenticación requerida.", 401)
    perfil = Usuario.objects.filter(user=request.user).first()
    ventas = Venta.objects.filter(usuario_id=perfil, completada=False)
    data = [ser_venta(v) for v in ventas]
    subtotal = sum(v["precio"] for v in data)
    iva = sum(v["iva"] for v in data)
    return JsonResponse(
        {"items": data, "subtotal": subtotal, "iva": iva, "total": subtotal + iva}
    )


def cart_add_api(request, track_id):
    from .r2_visibility import is_media_ready

    if request.method != "POST":
        return _method_not_allowed(["POST"])
    if not request.user.is_authenticated:
        return _err("Autenticación requerida.", 401)

    track = Track.objects.filter(id_track=track_id).first()
    if track is None or not is_media_ready(track):
        return _err("Track no encontrado.", 404)
    if track.is_retired:
        return _err(
            "Este track fue retirado del catalogo y no puede comprarse.",
            409,
        )
    perfil = Usuario.objects.filter(user=request.user).first()

    if track.usuario.user.username == ANON_USER_USERNAME:
        return _err(
            "Este track se conserva únicamente para compradores anteriores.", 409
        )
    if (
        HistorialCompra.objects.filter(usuario=perfil, track=track).exists()
        or HistorialVenta.objects.filter(comprador=request.user, track=track).exists()
    ):
        return _err(
            "Ya compraste este track anteriormente. Puedes descargarlo desde esta página.",
            409,
        )
    if Venta.objects.filter(usuario_id=perfil, track=track, completada=False).exists():
        return _err("Este track ya está agregado a tu carrito.", 409)

    precio = track.precio
    iva = int(round(precio * IVA_PCT))
    venta = Venta.objects.create(
        detalle=track.nombre_track,
        fecha=timezone.now(),
        precio=precio,
        iva=iva,
        precio_total=precio + iva,
        usuario_id=perfil,
        track=track,
    )
    return JsonResponse(ser_venta(venta), status=201)


def cart_remove_api(request, venta_id):
    if request.method != "DELETE":
        return _method_not_allowed(["DELETE"])
    if not request.user.is_authenticated:
        return _err("Autenticación requerida.", 401)
    perfil = Usuario.objects.filter(user=request.user).first()
    venta = Venta.objects.filter(
        pk=venta_id, usuario_id=perfil, completada=False
    ).first()
    if venta is None:
        return _err("Elemento no encontrado en tu carrito.", 404)
    venta.delete()
    return JsonResponse({"ok": True})


# --------------------------------------------------------------------------
# Pago — inicia el MISMO flujo Webpay de pago(); el retorno sigue siendo la
# vista HTML exito_carrito() de Felipe (allí vive la validación completa:
# commit, response_code==0, AUTHORIZED, buy_order, monto, session_id, y el
# registro atómico de HistorialCompra + HistorialVenta + delete(Venta)).
# El SPA solo necesita url_webpay para redirigir el navegador.
# --------------------------------------------------------------------------
def _webpay_tx():
    return Transaction(
        options=WebpayOptions(
            commerce_code=settings.TRANSBANK_COMMERCE_CODE,
            api_key=settings.TRANSBANK_API_KEY,
            integration_type=settings.TRANSBANK_INTEGRATION_TYPE,
        )
    )


@never_cache
def pago_init_api(request):
    from .subscription_payment_requests import (
        PaymentRequestError, parse_payment_request,
    )
    from .subscription_quotes import QuoteError, verify_quote

    def payment_error(error, status):
        return JsonResponse(
            {"code": error.code, "detail": str(error)},
            status=status,
        )

    def quote_error(error):
        return payment_error(
            error,
            400 if error.code == "invalid_quote" else 409,
        )

    if request.method != "POST":
        return _method_not_allowed(["POST"])
    if not request.user.is_authenticated:
        return _err("Autenticación requerida.", 401)
    try:
        payment_request = parse_payment_request(request)
    except PaymentRequestError as error:
        return payment_error(error, error.status)

    expected_owner = request.headers.get("X-Subscription-Owner")
    if (
        expected_owner is not None
        and expected_owner != str(request.user.pk)
    ):
        return JsonResponse(
            {
                "code": "identity_changed",
                "detail": "La identidad de la sesion ha cambiado.",
            },
            status=409,
        )
    suscripcion = None
    cart_snapshot = []
    subscription_id = payment_request.subscription_id
    if payment_request.is_subscription:

        artist = Usuario.objects.filter(
            user_id=request.user.pk,
            user__is_active=True,
            tipo_usu=Usuario.ARTISTA,
            cuenta_cerrada_en__isnull=True,
        ).exists()

        if not artist:
            return _err(
                "Solo los artistas habilitados pueden contratar.",
                403,
            )

        suscripcion = (
            Suscripcion.objects
            .select_related("user__user")
            .filter(
                pk=subscription_id,
                activo=True,
                user__tipo_usu=Usuario.PRODUCTOR,
                user__user__is_active=True,
                user__cuenta_cerrada_en__isnull=True,
            )
            .exclude(user__user_id=request.user.pk)
            .first()
        )

        if suscripcion is None:
            return JsonResponse(
                {
                    "code": "plan_unavailable",
                    "detail": "La membresia no esta disponible.",
                },
                status=404,
            )

        try:
            terms = verify_quote(
                payment_request.quote_token,
                request.user.pk,
                suscripcion,
            )
        except QuoteError as error:
            return quote_error(error)

        from .subscription_membership import has_active_subscription

        try:
            active = has_active_subscription(
                request.user.pk, suscripcion.pk,
            )
        except (ValueError, TypeError, OverflowError):
            return _err(
                "La contratacion existente requiere revision.",
                409,
            )

        if active:
            return _err(
                "Ya tienes una membresia activa para este plan.",
                409,
            )

        amount = terms["amount_clp"]
        return_view = "exito"
    else:
        perfil = Usuario.objects.filter(user=request.user).first()
        ventas = list(Venta.objects.filter(
            usuario_id=perfil, completada=False
        ).order_by("pk"))
        if not ventas:
            return _err("Tu carrito no tiene productos pendientes de pago.", 400)

        # Bloquear pagos nuevos de tracks retirados.
        if Venta.objects.filter(
            usuario_id=perfil,
            completada=False,
            track__is_retired=True,
        ).exists():
            return _err(
                "Tu carrito contiene un track retirado. Quitalo antes de pagar.",
                409,
            )

        cart_snapshot = [
            {
                "venta_id": v.pk,
                "track_id": v.track_id,
                "precio": int(v.precio),
                "iva": int(v.iva),
            }
            for v in ventas
        ]

        precio_total = sum(v.precio for v in ventas)
        iva_total = sum(v.iva for v in ventas)
        amount = int(round(float(precio_total + iva_total)))
        return_view = "exito_carrito"

    from .webpay_checkout_guard import (
        PaymentStartBlocked, create_pending_webpay_order,
    )
    try:
        wt = create_pending_webpay_order(
            user=request.user,
            amount=amount,
            suscripcion=suscripcion,
            cart_snapshot=cart_snapshot,
            **(
                {"quote_token": payment_request.quote_token}
                if payment_request.is_subscription else {}
            ),
        )
    except QuoteError as error:
        return quote_error(error)
    except PaymentStartBlocked as error:
        return _err(str(error), 409)
    return_url = request.build_absolute_uri(f"{reverse(return_view)}?spa=1")
    try:
        response = _webpay_tx().create(wt.buy_order, wt.session_id, amount, return_url)
        token = response["token"]
        if not isinstance(token, str) or not 1 <= len(token) <= 255:
            raise ValueError("Token Webpay invalido.")
        wt.webpay_token = token
        wt.save(update_fields=["webpay_token"])
    except Exception:
        # Un error de comunicacion no demuestra que Webpay
        # haya cancelado o rechazado la operacion.
        return _err(
            "No se pudo confirmar el inicio de Webpay. "
            "La orden requiere revision antes de reintentar.",
            502,
        )

    return JsonResponse(
        {
            "url_webpay": response["url"],
            "token_ws": response["token"],
            "buy_order": wt.buy_order,
            "amount": amount,
            "transaction_id": wt.id,
        }
    )


def pago_cancel_api(request, transaction_id):
    """Consulta Transbank antes de liberar una orden pendiente."""
    if request.method != "POST":
        return _method_not_allowed(["POST"])
    if not request.user.is_authenticated:
        return _err("Autenticación requerida.", 401)

    wt = WebpayTransaction.objects.filter(
        id=transaction_id,
        user=request.user,
    ).first()
    if wt is None:
        return _err("Transacción no encontrada.", 404)

    from .webpay_reconciliation import (
        OUTCOME_APPROVED,
        OUTCOME_CANCELLED,
        reconcile_pending_order,
    )

    resultado = reconcile_pending_order(
        wt.pk,
        user_id=request.user.id,
    )

    if resultado.outcome == OUTCOME_CANCELLED:
        return JsonResponse({
            "ok": True,
            "status": WebpayTransaction.ESTADO_CANCELADO,
        })

    if resultado.outcome == OUTCOME_APPROVED:
        return _err(
            "Transbank confirmó el pago. La orden requiere completar o revisar la entrega.",
            409,
        )

    return _err(
        "El pago sigue pendiente de verificación. "
        "No inicies otro pago hasta resolverlo.",
        409,
    )


# --------------------------------------------------------------------------
# Productor — upload delega en TrackForm + validaciones de upload_file()
# --------------------------------------------------------------------------
def upload_api(request):
    if request.method != "POST":
        return _err("Método no permitido.", 405)
    if not request.user.is_authenticated:
        return _err("Autenticación requerida.", 401)
    from django.db import transaction
    from app.r2_account_guard import lock_r2_upload_owner

    with transaction.atomic():
        if not lock_r2_upload_owner(request.user.pk):
            return _err(
                "La cuenta no esta habilitada para publicar.", 403
            )

        perfil = Usuario.objects.filter(
            user_id=request.user.pk,
            tipo_usu=Usuario.PRODUCTOR,
            cuenta_cerrada_en__isnull=True,
        ).first()

        if perfil is None:
            return _err("Solo los productores pueden subir pistas.", 403)

        post_data = request.POST.copy()
        post_data.setdefault("resource_type", "instrumental")
        post_data.setdefault("bpm", "140")
        post_data.setdefault("scale_key", "Am")
        post_data.setdefault("mood", "Oscuro")
        post_data.setdefault("has_stems", "false")
        post_data.setdefault("has_wav", "true")
        post_data.setdefault("has_midi", "false")
        post_data.setdefault("allow_free_download", "false")
        post_data.setdefault("has_watermark", "true")
        post_data.setdefault("duration", "30")
        genre_value = post_data.get("genero", "").strip()
        if genre_value and not genre_value.isdecimal():
            genre_names = {
                "Hip-Hop": "Hip-Hop",
                "Trap": "Hip-Hop",
                "Reggaeton": "Reggaeton",
                "Electronica": "Electronica",
                "R&B": "R&B",
                "Pop": "Pop",
                "Rock": "Rock",
                "Drill": "Metal",
                "Boom-Bap": "Jazz",
                "Soul": "Soul",
            }
            genre_name = genre_names.get(genre_value)
            if genre_name:
                genre, _ = Genero_Musical.objects.get_or_create(descripcion=genre_name)
                post_data["genero"] = str(genre.pk)
            else:
                post_data["genero"] = ""

        form = TrackForm(post_data, request.FILES)
        archivos_ok = True
        errores = {}

        import mutagen

        audio = request.FILES.get("track")
        formatos_audio = {".mp3", ".wav", ".flac", ".m4a", ".aac", ".ogg"}
        if audio:
            ext = "." + audio.name.lower().rsplit(".", 1)[-1] if "." in audio.name else ""
            if ext not in formatos_audio:
                archivos_ok = False
                errores["track"] = "Archivo de audio inválido. Solo MP3, WAV, FLAC, M4A, AAC u OGG."
            else:
                try:
                    audio.seek(0)
                    if mutagen.File(audio) is None:
                        archivos_ok = False
                        errores["track"] = "El archivo seleccionado no contiene un audio válido."
                except Exception:
                    archivos_ok = False
                    errores["track"] = "No fue posible validar el audio."
                finally:
                    try:
                        audio.seek(0)
                    except Exception:
                        pass
        else:
            archivos_ok = False
            errores["track"] = "Debes seleccionar un archivo de audio."

        if not form.is_valid() or not archivos_ok:
            errs = {k: [str(m) for m in v] for k, v in form.errors.items()}
            errs.update({k: [v] for k, v in errores.items()})
            return JsonResponse({"detail": "Errores de validación.", "errors": errs}, status=400)

        track = form.save(commit=False)
        track.usuario = perfil
        track.save()
        try:
            generar_preview_audio(track)
        except Exception:

            transaction.set_rollback(True)

            return _err(
                "No fue posible generar el preview.",
                500,
            )

        return JsonResponse(ser_track(track, request.user), status=201)


def track_cover_api(request, track_id):
    """Entrega una portada R2 sin exponer la clave ni la URL del bucket."""
    if request.method != "GET":
        return _method_not_allowed(["GET"])

    track = (
        Track.objects.select_related("usuario")
        .filter(id_track=track_id)
        .first()
    )
    if track is None or not getattr(track, "r2_cover_key", ""):
        return _err("Portada no disponible.", 404)

    from app.r2_cover_bridge import serve_private_r2_cover

    from .track_retirement_access import can_access_retired_track

    if track.is_retired and not can_access_retired_track(request.user, track):
        return _err("Portada no disponible.", 404)

    return serve_private_r2_cover(request, track)


def track_update_api(request, track_id):
    if request.method not in ("PATCH", "PUT"):
        return _err("Método no permitido.", 405)
    if not request.user.is_authenticated:
        return _err("Autenticación requerida.", 401)
    from django.db import transaction
    from app.r2_account_guard import lock_r2_upload_owner

    with transaction.atomic():
        if not lock_r2_upload_owner(request.user.pk):
            return _err("La cuenta no esta habilitada para editar.", 403)

        t = (
            Track.objects
            .select_for_update()
            .filter(pk=track_id)
            .first()
        )

        if t is None:
            return _err("Track no encontrado.", 404)

        if t.usuario.user_id != request.user.pk:
            return _err("No tienes permisos sobre este track.", 403)

        if t.is_retired:
            return _err("No se puede editar un track retirado.", 409)

        campos_actualizados = set()
        # Misma restricción de editar_track: no se reemplaza el audio si ya hay ventas.
        if request.content_type.startswith("multipart/"):
            body, files = _multipart_body(request)
        else:
            body, files = _json_body(request), request.FILES
        if "genero" in body:
            genre_value = str(body["genero"]).strip()
            genre_names = {
                "Hip-Hop": "Hip-Hop",
                "Trap": "Hip-Hop",
                "Reggaeton": "Reggaeton",
                "Electronica": "Electronica",
                "R&B": "R&B",
                "Pop": "Pop",
                "Rock": "Rock",
                "Drill": "Metal",
                "Boom-Bap": "Jazz",
                "Soul": "Soul",
            }
            genre_name = genre_names.get(genre_value)
            if genre_name:
                t.genero, _ = Genero_Musical.objects.get_or_create(descripcion=genre_name)
            elif genre_value.isdecimal():
                genero = Genero_Musical.objects.filter(pk=int(genre_value)).first()
                if genero is None:
                    return _err("El género indicado no existe.", 400)
                t.genero = genero
            else:
                return _err("El género indicado no es válido.", 400)
            campos_actualizados.add("genero")

        from django.core.exceptions import ValidationError
        from .metadata_validation import validate_d9_field

        editable = {
            "nombre_track", "precio", "descripcion", "subgenre", "resource_type", "bpm",
            "scale_key", "mood", "has_stems", "has_wav", "has_midi",
            "allow_free_download", "has_watermark", "duration",
        }
        for campo in editable:
            if campo not in body:
                continue
            valor = body[campo]
            if campo in {"bpm", "mood", "resource_type", "has_stems"}:
                try:
                    valor = validate_d9_field(campo, valor)
                except ValidationError as exc:
                    return JsonResponse(
                        {"detail": "Errores de validación.", "errors": {campo: exc.messages}},
                        status=400,
                    )
            elif campo in {"precio", "duration"}:
                try:
                    valor = int(valor)
                except (TypeError, ValueError):
                    return _err(f"El campo {campo} debe ser un número entero.", 400)
            elif campo in {"has_wav", "has_midi", "allow_free_download", "has_watermark"}:
                valor = str(valor).lower() in {"true", "1", "on"}
            setattr(t, campo, valor)
            campos_actualizados.add(campo)
        cover_token = body.get("cover_upload_token")
        old_cover_key = getattr(t, "r2_cover_key", "") or ""
        new_cover_key = ""
        cover_client = None
        cover_bucket = None

        if cover_token is not None and files.get("foto"):
            return _err(
                "No se permite combinar una portada local y una portada R2.",
                400,
            )

        if cover_token is not None:
            from app.r2_presign import (
                r2_configuration,
                r2_client,
                r2_uploads_enabled,
            )
            from app.r2_registration_guard import (
                R2RegistrationGuardError,
                validate_r2_cover_token,
            )
            from app.r2_registration_prepare import (
                R2RegistrationPrepareError,
                prepare_r2_cover_upload,
            )
            from app.r2_upload_http import _bucket
            from app.r2_cover_delivery import is_owned_r2_cover_key

            if not r2_uploads_enabled():
                return _err("Las subidas R2 estan desactivadas.", 503)

            try:
                validate_r2_cover_token(
                    upload_token=cover_token,
                    user_id=request.user.pk,
                )
            except R2RegistrationGuardError:
                return _err("La autorizacion de portada no es valida o ha caducado.", 400)

            try:
                config = r2_configuration()
                if not isinstance(config, dict):
                    return _err("Configuracion R2 no disponible.", 503)

                cover_bucket = _bucket(config)
                if not isinstance(cover_bucket, str) or not cover_bucket.strip():
                    return _err("Bucket R2 no configurado.", 503)

                cover_client = r2_client(config)
                if cover_client is None:
                    return _err("Cliente R2 no disponible.", 503)
            except Exception:
                logging.getLogger(__name__).exception(
                    "No fue posible iniciar el reemplazo de portada R2."
                )
                return _err("No se pudo iniciar el almacenamiento R2.", 503)

            try:
                cover_draft = prepare_r2_cover_upload(
                    client=cover_client,
                    bucket=cover_bucket,
                    user_id=request.user.pk,
                    upload_token=cover_token,
                )
            except R2RegistrationGuardError:
                return _err("La autorizacion de portada no es valida o ha caducado.", 400)
            except R2RegistrationPrepareError:
                logging.getLogger(__name__).exception(
                    "No fue posible promover la nueva portada R2."
                )
                return _err("No fue posible preparar la portada en R2.", 503)

            new_cover_key = getattr(cover_draft, "private_key", "")
            if not is_owned_r2_cover_key(request.user.pk, new_cover_key):
                return _err("La ruta privada de la portada no es valida.", 503)

            t.r2_cover_key = new_cover_key
            campos_actualizados.add("r2_cover_key")

        elif files.get("foto"):
            if old_cover_key:
                return _err(
                    "Esta cancion utiliza una portada R2. Selecciona una nueva portada para subirla mediante R2.",
                    400,
                )

            foto_field = TrackForm(instance=t).fields["foto"]
            try:
                t.foto = foto_field.clean(files["foto"])
                campos_actualizados.add("foto")
            except ValidationError as exc:
                return JsonResponse(
                    {"detail": "La portada no es una imagen valida.", "errors": {"foto": exc.messages}},
                    status=400,
                )

        try:

            if campos_actualizados:
                t.save(
                    update_fields=sorted(campos_actualizados)
                )

        except Exception:

            # Conservar objetos nuevos ante incertidumbre.
            # No eliminar archivos si el guardado falla.
            if new_cover_key:
                logging.getLogger(__name__).warning(
                    "Portada R2 pendiente de conciliacion tras fallo de guardado."
                )

            raise

        if (
            old_cover_key
            and old_cover_key != new_cover_key
            and cover_client is not None
            and cover_bucket
            and is_owned_r2_cover_key(request.user.pk, old_cover_key)
        ):

            from types import SimpleNamespace
            from functools import partial

            from app.r2_upload_workflow import (
                _delete_private_if_unattached,
            )

            transaction.on_commit(
                partial(
                    _delete_private_if_unattached,
                    cover_client,
                    cover_bucket,
                    SimpleNamespace(private_key=old_cover_key),
                    None,
                    "r2_cover_key",
                ),
                robust=True,
            )

        return JsonResponse(ser_track(t, request.user))


def track_delete_api(request, track_id):

    from django.db import transaction
    from app.r2_account_guard import lock_r2_upload_owner

    if request.method != "POST":
        return _err("Metodo no permitido.", 405)

    if not request.user.is_authenticated:
        return _err("Autenticacion requerida.", 401)

    with transaction.atomic():

        if not lock_r2_upload_owner(request.user.pk):
            return _err("Cuenta no habilitada.", 403)

        track = (
            Track.objects.select_for_update()
            .filter(pk=track_id)
            .first()
        )

        if track is None:
            return _err("Track no encontrado.", 404)

        if track.usuario.user_id != request.user.pk:
            return _err("No tienes permisos sobre este track.", 403)

        if not track.is_retired:
            track.is_retired = True
            track.save(update_fields=["is_retired"])

        return JsonResponse({"ok": True, "retired": True})


def claim_free_track_api(request, track_id):
    if request.method != "POST":
        return _method_not_allowed(["POST"])

    if not request.user.is_authenticated:
        return _err("Autenticaci\u00f3n requerida.", 401)

    from django.db import transaction

    from app.r2_account_guard import lock_r2_upload_owner

    with transaction.atomic():

        if not lock_r2_upload_owner(request.user.pk):
            return _err("Cuenta no habilitada.", 403)

        profile = Usuario.objects.select_for_update().filter(
            user=request.user
        ).first()

        if profile is None:
            return _err(
                "No se encontr\u00f3 el perfil de esta cuenta.",
                404,
            )

        track = Track.objects.select_for_update().filter(
            id_track=track_id,
            media_status="ready",
        ).first()

        if track is None:
            return _err("Track no encontrado.", 404)

        if track.is_retired:
            return _err(
                "Este track fue retirado del catalogo.",
                409,
            )

        if track.precio != 0:
            return _err(
                "Este track no es gratuito.",
                409,
            )

        existentes = HistorialCompra.objects.filter(
            usuario=profile,
            track=track,
        )

        # Nunca reclasificar una adquisicion anterior.
        if existentes.exists():
            return JsonResponse({"ok": True})

        # No convertir una venta historica en gratuita.
        if HistorialVenta.objects.filter(
            comprador=request.user,
            track=track,
        ).exists():
            return _err(
                "Existe una compra historica de este track.",
                409,
            )

        HistorialCompra.objects.create(
            usuario=profile,
            track=track,
            origen_adquisicion=HistorialCompra.ORIGEN_GRATUITO,
        )

    return JsonResponse({"ok": True})


def license_api(request, track_id):
    """Consulta la licencia persistente del comprador autenticado."""
    if request.method != "GET":
        return _method_not_allowed(["GET"])

    if not request.user.is_authenticated:
        return _err("Autenticacion requerida.", 401)

    profile = Usuario.objects.filter(user=request.user).first()

    if profile is None:
        return _err("Perfil no encontrado.", 404)

    purchase = HistorialCompra.objects.filter(
        usuario=profile,
        track_id=track_id,
    ).select_related(
        "track__usuario__user",
        "track__genero",
    ).first()

    if purchase is None:
        return _err("No existe una compra registrada.", 404)

    track = purchase.track

    from .models import Licencia
    from .license_service import verify_license

    licencia = Licencia.objects.select_related(
        "compra",
        "transaccion",
    ).filter(compra=purchase).first()

    buyer = {
        "id": request.user.pk,
        "username": request.user.username,
        "nombre_artistico": profile.nombre_artistico,
    }

    if licencia is not None:
        if not verify_license(licencia):
            return _err(
                "La licencia no supera la verificacion.",
                409,
            )

        orden = licencia.transaccion
        linea = next(
            (
                item for item in orden.cart_snapshot
                if isinstance(item, dict)
                and item.get("track_id") == track.pk
            ),
            None,
        )

        if linea is None:
            return _err("Licencia inconsistente.", 409)

        return JsonResponse({
            "license_code": licencia.license_code,
            "verification_hash": licencia.verification_hash,
            "issue_date": licencia.issued_at.isoformat(),
            "purchase_reference": licencia.buy_order,
            "amount_clp": linea["precio"] + linea["iva"],
            "track": ser_track(track, request.user),
            "buyer": buyer,
            "verified": True,
            "record_type": "paid_license",
        })

    # El origen historico prevalece sobre el precio actual.
    # No confundir este comprobante con una licencia D10.
    if purchase.origen_adquisicion == HistorialCompra.ORIGEN_GRATUITO:
        payload = "|".join((
            str(purchase.pk),
            str(request.user.pk),
            str(track.pk),
            "0",
            purchase.fecha_compra.isoformat(),
        ))

        signature = hmac.new(
            settings.SECRET_KEY.encode("utf-8"),
            payload.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()

        return JsonResponse({
            "license_code": f"BC-{purchase.pk:08d}",
            "verification_hash": signature,
            "issue_date": purchase.fecha_compra.isoformat(),
            "purchase_reference": f"HIST-{purchase.pk}",
            "amount_clp": 0,
            "track": ser_track(track, request.user),
            "buyer": buyer,
            "verified": False,
            "record_type": "legacy_free_receipt",
        })

    # No crear licencias automaticamente durante un GET.
    return _err(
        "La licencia de esta compra aun no ha sido emitida.",
        404,
    )


def mis_ventas_api(request):
    if request.method != "GET":
        return _method_not_allowed(["GET"])
    if not request.user.is_authenticated:
        return _err("Autenticación requerida.", 401)
    ventas = HistorialVenta.objects.filter(
        track__usuario__user=request.user
    ).select_related("track", "comprador")
    return JsonResponse(
        [
            {
                "id": v.pk,
                "comprador": (
                    {"id": v.comprador.id, "username": v.comprador.username}
                    if v.comprador
                    else None
                ),
                "precio": float(v.precio),
                "track": ser_track(v.track),
                "fecha_venta": v.fecha_venta.isoformat(),
            }
            for v in ventas
        ],
        safe=False,
    )


# --------------------------------------------------------------------------
# Usuario / artista
# --------------------------------------------------------------------------
def mis_compras_api(request):
    if request.method != "GET":
        return _method_not_allowed(["GET"])
    if not request.user.is_authenticated:
        return _err("Autenticación requerida.", 401)
    perfil = Usuario.objects.filter(user=request.user).first()
    compras = HistorialCompra.objects.filter(usuario=perfil).select_related("track")
    return JsonResponse(
        [
            {
                "id": c.pk,
                "track": ser_track(c.track),
                "fecha_compra": c.fecha_compra.isoformat(),
            }
            for c in compras
        ],
        safe=False,
    )


def mis_compras_confirmadas_api(request):
    """Devuelve solo líneas de carrito autorizadas y entregadas al usuario propio."""
    if request.method != "GET":
        return _method_not_allowed(["GET"])
    if not request.user.is_authenticated:
        return _err("Autenticación requerida.", 401)

    perfil = Usuario.objects.filter(user=request.user).first()
    if perfil is None or perfil.tipo_usu != Usuario.ARTISTA:
        return JsonResponse([], safe=False)

    ordenes = WebpayTransaction.objects.filter(
        user=request.user,
        status=WebpayTransaction.ESTADO_AUTORIZADO,
        fulfilled_at__isnull=False,
        suscripcion__isnull=True,
    ).order_by("-fulfilled_at", "-pk")

    lineas_por_orden = []
    ids_track = set()
    for orden in ordenes:
        snapshot = orden.cart_snapshot
        if not isinstance(snapshot, list) or not snapshot:
            continue
        lineas = []
        ids_orden = set()
        for item in snapshot:
            if not isinstance(item, dict):
                lineas = []
                break
            venta_id, track_id, precio, iva = (
                item.get("venta_id"),
                item.get("track_id"),
                item.get("precio"),
                item.get("iva"),
            )
            if any(type(value) is not int for value in (venta_id, track_id, precio, iva)):
                lineas = []
                break
            if venta_id <= 0 or track_id <= 0 or precio < 0 or iva < 0 or track_id in ids_orden:
                lineas = []
                break
            ids_orden.add(track_id)
            lineas.append({"track_id": track_id, "precio": precio, "iva": iva})
        if not lineas or sum(row["precio"] + row["iva"] for row in lineas) != int(orden.amount):
            continue
        lineas_por_orden.append((orden, lineas))
        ids_track.update(row["track_id"] for row in lineas)

    tracks = Track.objects.select_related("usuario__user", "genero").in_bulk(ids_track)
    historial_ids = set(
        HistorialCompra.objects.filter(
            usuario=perfil,
            track_id__in=ids_track,
        ).values_list("track_id", flat=True)
    )
    from .r2_visibility import is_media_ready

    resultado = []
    for orden, lineas in lineas_por_orden:
        for linea in lineas:
            track = tracks.get(linea["track_id"])
            if track is None or linea["track_id"] not in historial_ids:
                continue
            resultado.append(
                {
                    "id": f"{orden.pk}:{track.pk}",
                    "transaction_id": orden.pk,
                    "buy_order": orden.buy_order,
                    "order_amount": int(orden.amount),
                    "line_amount": linea["precio"] + linea["iva"],
                    "fecha_compra": orden.fulfilled_at.isoformat(),
                    "status": orden.status,
                    "download_available": is_media_ready(track)
                    and (
                        bool(track.r2_object_key)
                        if track.storage_backend == "r2"
                        else bool(track.track)
                    ),
                    "track": ser_track(track, request.user),
                }
            )
    return JsonResponse(resultado, safe=False)


def like_toggle_api(request, track_id):
    if request.method != "POST":
        return _err("Método no permitido.", 405)
    if not request.user.is_authenticated:
        return _err("Autenticación requerida.", 401)
    track = Track.objects.filter(id_track=track_id).first()
    perfil = Usuario.objects.filter(user=request.user).first()
    if track is None or perfil is None:
        return _err("No encontrado.", 404)
    if perfil.tipo_usu != Usuario.ARTISTA:
        return _err("Solo un artista puede guardar pistas como favoritas.", 403)
    body = _json_body(request)
    if not isinstance(body, dict):
        return _err("El cuerpo de la solicitud debe ser un objeto JSON.", 400)
    desired_state = body.get("liked")
    if "liked" in body and type(desired_state) is not bool:
        return _err("El campo liked debe ser verdadero o falso.", 400)
    if type(desired_state) is bool:
        if desired_state:
            perfil.tracks_gustados.add(track)
        else:
            perfil.tracks_gustados.remove(track)
        return JsonResponse({"liked": desired_state})
    if perfil.tracks_gustados.filter(pk=track.pk).exists():
        perfil.tracks_gustados.remove(track)
        return JsonResponse({"liked": False})
    perfil.tracks_gustados.add(track)
    return JsonResponse({"liked": True})


def comments_api(request, track_id):
    track = Track.objects.filter(id_track=track_id).first()
    if track is None:
        return _err("Track no encontrado.", 404)
    if request.method == "GET":
        return JsonResponse(
            [ser_comentario(c) for c in track.comentarios.select_related("usuario")],
            safe=False,
        )
    if request.method == "POST":
        if not request.user.is_authenticated:
            return _err("Autenticación requerida.", 401)
        contenido = (_json_body(request).get("contenido") or "").strip()
        if not contenido:
            return _err("El comentario no puede estar vacío.", 400)
        c = Comentario.objects.create(
            usuario=request.user, track=track, contenido=contenido
        )
        return JsonResponse(ser_comentario(c), status=201)
    if request.method == "DELETE":
        if not request.user.is_authenticated:
            return _err("Autenticación requerida.", 401)
        comment_id = request.GET.get("id")
        comentario = Comentario.objects.filter(
            pk=comment_id,
            track=track,
            usuario=request.user,
        ).first()
        if comentario is None:
            return _err("Comentario no encontrado.", 404)
        comentario.delete()
        return JsonResponse({"ok": True})
    return _method_not_allowed(["GET", "POST", "DELETE"])


def usuarios_api(request):
    if request.method != "GET":
        return _method_not_allowed(["GET"])
    usuarios = (
        User.objects.filter(
            usuario__isnull=False,
            usuario__cuenta_cerrada_en__isnull=True,
        )
        .exclude(username=ANON_USER_USERNAME)
        .select_related("usuario")
        .order_by("username")
    )
    return JsonResponse([ser_user_public(u) for u in usuarios], safe=False)


def perfil_propio_api(request):
    if request.method not in ("PATCH", "PUT", "POST"):
        return _method_not_allowed(["PATCH", "POST", "PUT"])
    if not request.user.is_authenticated:
        return _err("Autenticación requerida.", 401)
    perfil = Usuario.objects.filter(user=request.user).first()
    if perfil is None:
        return _err("No se encontró el perfil de esta cuenta.", 404)

    data, files = _multipart_body(request)
    form = UsuarioUpdateForm(data, files, instance=perfil)
    if not form.is_valid():
        return JsonResponse(
            {
                "detail": "Revisa los datos del perfil.",
                "errors": {
                    field: [str(message) for message in messages]
                    for field, messages in form.errors.items()
                },
            },
            status=400,
        )
    form.save()
    return JsonResponse(ser_user_private(request.user))


def iniciar_eliminacion_cuenta_api(request):
    if request.method != "POST":
        return _method_not_allowed(["POST"])
    if not request.user.is_authenticated:
        return _err("Autenticación requerida.", 401)
    body = _json_body(request)
    if not request.user.check_password(body.get("password", "")):
        return _err("La contraseña no es correcta. Tu cuenta no fue eliminada.", 400)
    if not request.user.email:
        return _err("Tu cuenta no tiene un correo registrado.", 400)

    codigo = f"{secrets.randbelow(1000000):06d}"
    request.session["eliminar_cuenta_codigo_hash"] = make_password(codigo)
    request.session["eliminar_cuenta_usuario_id"] = request.user.pk
    request.session["eliminar_cuenta_codigo_creado"] = timezone.now().timestamp()
    request.session["eliminar_cuenta_intentos"] = 0
    context = {"usuario": request.user, "codigo": codigo}
    text_content = (
        f"Hola {request.user.first_name or request.user.username},\n\n"
        "Recibimos una solicitud para eliminar definitivamente tu cuenta de BeatsCloud.\n\n"
        f"Tu código de verificación es: {codigo}\n\n"
        "Este código vence en 15 minutos. No lo compartas con nadie."
    )
    email = EmailMultiAlternatives(
        subject="Confirma la eliminación de tu cuenta | BeatsCloud",
        body=text_content,
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[request.user.email],
    )
    email.attach_alternative(
        render_to_string("emails/confirmar_eliminacion_cuenta.html", context),
        "text/html",
    )
    try:
        email.send(fail_silently=False)
    except Exception:
        request.session.pop("eliminar_cuenta_codigo_hash", None)
        request.session.pop("eliminar_cuenta_usuario_id", None)
        request.session.pop("eliminar_cuenta_codigo_creado", None)
        request.session.pop("eliminar_cuenta_intentos", None)
        logging.getLogger(__name__).exception("No se pudo enviar el código de eliminación de cuenta.")
        return _err("No pudimos enviar el código de verificación. Tu cuenta no fue eliminada.", 503)
    return JsonResponse({"detail": "Enviamos un código de verificación a tu correo."})


def confirmar_eliminacion_cuenta_api(request):
    if request.method != "POST":
        return _method_not_allowed(["POST"])
    if not request.user.is_authenticated:
        return _err("Autenticación requerida.", 401)
    body = _json_body(request)
    session = request.session
    code_hash = session.get("eliminar_cuenta_codigo_hash")
    if (
        not code_hash
        or session.get("eliminar_cuenta_usuario_id") != request.user.pk
        or session.get("eliminar_cuenta_codigo_creado") is None
    ):
        return _err("La verificación no es válida o ya terminó. Solicita un nuevo código.", 400)
    elapsed = timezone.now().timestamp() - float(session["eliminar_cuenta_codigo_creado"])
    if elapsed > 900:
        return _err("El código venció. Solicita uno nuevo para continuar.", 400)
    attempts = int(session.get("eliminar_cuenta_intentos", 0))
    if attempts >= 5:
        return _err("Superaste el máximo de intentos. Solicita un nuevo código.", 400)
    if not check_password(str(body.get("codigo", "")).strip(), code_hash):
        attempts += 1
        session["eliminar_cuenta_intentos"] = attempts
        return _err(
            "Código incorrecto. " + (
                "Superaste el máximo de intentos; solicita un nuevo código."
                if attempts >= 5 else f"Te quedan {5 - attempts} intento(s)."
            ),
            400,
        )

    profile = Usuario.objects.filter(user=request.user).first()
    if profile is None:
        return _err("No se encontró el perfil de esta cuenta.", 404)
    from .views import (
        _hay_webpay_sin_resolver,
        EliminacionCuentaBloqueada,
        EliminacionCuentaConLicencias,
    )
    if _hay_webpay_sin_resolver(request.user):
        return _err('Hay pagos pendientes de conciliación o entrega.', 409)

    for key in (
        "eliminar_cuenta_codigo_hash",
        "eliminar_cuenta_usuario_id",
        "eliminar_cuenta_codigo_creado",
        "eliminar_cuenta_intentos",
    ):
        session.pop(key, None)
    from .views import _ejecutar_eliminacion_cuenta

    try:
        _ejecutar_eliminacion_cuenta(request, profile)
    except EliminacionCuentaConLicencias as exc:
        return _err(str(exc), 409)

    except EliminacionCuentaBloqueada:
        return _err('Hay pagos pendientes de conciliación o entrega.', 409)
    return JsonResponse({"ok": True})


def perfil_publico_api(request, username):
    from .r2_visibility import only_ready_tracks

    if request.method != "GET":
        return _method_not_allowed(["GET"])
    u = User.objects.filter(
        username=username,
        usuario__cuenta_cerrada_en__isnull=True,
    ).first()
    if u is None or u.username == ANON_USER_USERNAME:
        return _err("Perfil no encontrado.", 404)
    data = ser_user_public(u)
    try:
        perfil = u.usuario
    except (Usuario.DoesNotExist, AttributeError):
        perfil = None
    if perfil is not None:
        tracks = only_ready_tracks(
            Track.objects.filter(usuario=perfil, is_retired=False)
        ).order_by("-id_track")
        data["tracks"] = [ser_track(t, request.user) for t in tracks]
    else:
        data["tracks"] = []
    return JsonResponse(data)


def ser_subscription_plan(plan):
    return {
        "id_sus": plan.id_sus,
        "detalle": plan.detalle,
        "precio": plan.precio,
        "descripcion": plan.descripcion,
        "beneficios": plan.beneficios,
        "activo": plan.activo,
        "duracion_cantidad": plan.duracion_cantidad,
        "duracion_unidad": plan.duracion_unidad,
        "user": ser_user_public(plan.user.user),
    }


def suscripciones_api(request):
    from django.db.models import Q
    from .subscription_plans import validate_subscription_plan
    from .subscription_membership import subscription_periods

    if request.method == "POST":
        if not request.user.is_authenticated:
            return _err("Autenticación requerida.", 401)

        perfil = Usuario.objects.filter(user=request.user).first()

        if perfil is None or perfil.tipo_usu != Usuario.PRODUCTOR:
            return _err("Solo los productores pueden crear planes.", 403)

        try:
            valores = validate_subscription_plan(_json_body(request))
        except ValueError as error:
            return _err(str(error), 400)

        plan = Suscripcion.objects.create(user=perfil, **valores)

        return JsonResponse(
            ser_subscription_plan(plan),
            status=201,
        )

    if request.method != "GET":
        return _method_not_allowed(["GET", "POST"])

    visibles = Q(
        activo=True,
        user__tipo_usu=Usuario.PRODUCTOR,
        user__user__is_active=True,
    )

    if request.user.is_authenticated:
        visibles |= Q(user__user=request.user)
        visibles |= Q(
            pk__in=list(subscription_periods(request.user.pk))
        )

    qs = (
        Suscripcion.objects
        .select_related("user__user")
        .filter(visibles)
        .order_by("-id_sus")
    )

    uid = request.GET.get("user")

    if uid:
        if not uid.isascii() or not uid.isdigit() or len(uid) > 10:
            return _err("Productor no válido.", 400)

        uid = int(uid)

        if not 1 <= uid <= 2147483647:
            return _err("Productor no válido.", 400)

        qs = qs.filter(user_id=uid)

    return JsonResponse(
        [ser_subscription_plan(plan) for plan in qs],
        safe=False,
    )


def suscripcion_detalle_api(request, suscripcion_id):
    from django.db import transaction
    from .subscription_plans import validate_subscription_plan

    if request.method != "PATCH":
        return _method_not_allowed(["PATCH"])

    if not request.user.is_authenticated:
        return _err("Autenticación requerida.", 401)

    perfil = Usuario.objects.filter(user=request.user).first()

    if perfil is None or perfil.tipo_usu != Usuario.PRODUCTOR:
        return _err("Solo los productores pueden editar planes.", 403)

    with transaction.atomic():
        plan = (
            Suscripcion.objects.select_for_update()
            .filter(pk=suscripcion_id, user=perfil)
            .first()
        )

        if plan is None:
            return _err("Plan de suscripción no encontrado.", 404)

        try:
            valores = validate_subscription_plan(
                _json_body(request),
                partial=True,
            )
        except ValueError as error:
            return _err(str(error), 400)

        for campo, valor in valores.items():
            setattr(plan, campo, valor)

        plan.save(update_fields=list(valores))

    return JsonResponse(ser_subscription_plan(plan))

# --------------------------------------------------------------------------
# URLs — se agregan al urlpatterns de app/urls.py con UNA sola línea
# --------------------------------------------------------------------------
from django.urls import path  # noqa: E402

from app.r2_presign import r2_presign_upload_api, r2_confirm_upload_api

urlpatterns = [
    path("api/csrf/", csrf_token, name="api_csrf"),
    path("api/auth/accounts/", account_switch_api.account_list_api, name="api_account_list"),
    path("api/auth/accounts/add/", account_switch_api.account_add_api, name="api_account_add"),
    path("api/auth/accounts/switch/", account_switch_api.account_switch_api, name="api_account_switch"),
    path("api/session/", session_view, name="api_session"),
    path("api/auth/login/", login_api, name="api_login"),
    path("api/auth/logout/", logout_api, name="api_logout"),
    path("api/auth/registro/", registro_api, name="api_registro"),
    path("api/auth/activar/", activar_cuenta_api, name="api_activar_cuenta"),
    path("api/auth/password-reset/", solicitar_restauracion_contrasena_api, name="api_password_reset"),
    path("api/auth/password-reset/confirm/", confirmar_restauracion_contrasena_api, name="api_password_reset_confirm"),
    path("api/auth/account-deletion/start/", iniciar_eliminacion_cuenta_api, name="api_account_deletion_start"),
    path("api/auth/account-deletion/confirm/", confirmar_eliminacion_cuenta_api, name="api_account_deletion_confirm"),
    path("api/usuarios/", usuarios_api, name="api_usuarios"),
    path("api/catalogo/", catalogo_api, name="api_catalogo"),
    path("api/perfil/", perfil_propio_api, name="api_profile_update"),
    path("api/track/<int:track_id>/", track_detail_api, name="api_track"),
    path("api/track/<int:track_id>/cover/", track_cover_api, name="api_track_cover"),
    path("api/track/<int:track_id>/preview/", preview_stream_api, name="api_preview"),
    path("api/track/<int:track_id>/reproducir/", full_stream_api, name="api_full"),
    path("api/track/<int:track_id>/descargar/", download_api, name="api_download"),
    path("api/track/<int:track_id>/delete/", track_delete_api, name="api_delete"),
    path("api/track/<int:track_id>/claim-free/", claim_free_track_api, name="api_claim_free"),
    path("api/track/<int:track_id>/license/", license_api, name="api_license"),
    path("api/track/<int:track_id>/comentarios/", comments_api, name="api_comments"),
    path("api/carrito/", cart_list_api, name="api_cart"),
    path("api/carrito/agregar/<int:track_id>/", cart_add_api, name="api_cart_add"),
    path("api/carrito/<int:venta_id>/", cart_remove_api, name="api_cart_remove"),
    path("api/pago/", pago_init_api, name="api_pago"),
    path("api/pago/cancelar/<int:transaction_id>/", pago_cancel_api, name="api_pago_cancel"),
    path("api/r2/presign/", r2_presign_upload_api, name="r2_presign_upload"),
    path("api/r2/confirm/", r2_confirm_upload_api, name="r2_confirm_upload"),
    path("api/upload/", upload_api, name="api_upload"),
    path("api/mis-ventas/", mis_ventas_api, name="api_sales"),
    path("api/mis-compras/", mis_compras_api, name="api_purchases"),
    path("api/mis-compras/confirmadas/", mis_compras_confirmadas_api, name="api_confirmed_purchases"),
    path("api/like/<int:track_id>/", like_toggle_api, name="api_like"),
    path("api/perfil/<str:username>/", perfil_publico_api, name="api_profile"),
    path("api/suscripciones/", suscripciones_api, name="api_suscripciones"),
    path(
        "api/suscripciones/<int:suscripcion_id>/",
        suscripcion_detalle_api,
        name="api_suscripcion_detalle",
    ),
]


# --------------------------------------------------------------------------
# CORS mínimo sin dependencias nuevas (solo para desarrollo local del SPA).
# Uso opcional en beatcloud/urls.py:
#     from app.api_shim import wrap_with_api
#     urlpatterns = wrap_with_api(urlpatterns)
# --------------------------------------------------------------------------
ALLOWED_ORIGIN = "http://localhost:3000"


def _corsify(response):
    origin = ALLOWED_ORIGIN
    response["Access-Control-Allow-Origin"] = origin
    response["Access-Control-Allow-Credentials"] = "true"
    response["Access-Control-Allow-Methods"] = "GET, POST, PATCH, PUT, DELETE, OPTIONS"
    response["Access-Control-Allow-Headers"] = "X-CSRFToken, Content-Type, Accept"
    response["Vary"] = "Origin"
    return response


def wrap_with_api(base_patterns):
    def middleware(get_response):
        def handler(request):
            if request.path.startswith("/api/"):
                from django.urls import get_resolver

                resolver = get_resolver(list(urlpatterns))
                match = resolver.resolve(request.path_info)
                view = match.func
                request.resolver_match = match
                if request.method == "OPTIONS":
                    resp = JsonResponse({}, status=200)
                else:
                    resp = view(request, *match.args, **match.kwargs)
                return _corsify(resp)
            return get_response(request)

        return handler

    # Devuelve (patterns_nuevos, factory_de_middleware) — el README explica cómo montarlo
    return list(base_patterns) + list(urlpatterns), middleware
