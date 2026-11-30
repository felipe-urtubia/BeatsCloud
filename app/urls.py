from django.contrib.auth import views as auth_views
from django.urls import path

from .views import (
    inicio, registro, activar_cuenta, perfil_artista, perfil_productor, perfil,
    editar_perfil, upload_file, editar_perfil_p, catalogo, perfil_artista1,
    perfil_productor1, detalle_track, descargar_track, reproducir_track, reproducir_preview_track,
    agregar_comentario, eliminar_comentario, perfil2, carrito,
    agregar_al_carrito, eliminar_del_carrito, dar_like, recuperar_contrasena,
    recuperar_contrasena_success, exito, exito_carrito, pago, cancelado, catalogo_usuarios,
    ingresar_suscripcion_view, editar_track, eliminar_track, realizar_pago,
    cancelar_pago_pendiente, eliminar_cuenta, confirmar_eliminacion_cuenta, sobre_nosotros,
)

from app.account_password_reset import BeatsCloudPasswordResetConfirmView

urlpatterns = [
    path('', inicio, name='inicio'),
    path('registro/', registro, name='registro'),
    path('activar/<uidb64>/<token>/', activar_cuenta, name='activar_cuenta'),
    path('perfil/', perfil, name='perfil'),
    path('cuenta/eliminar/', eliminar_cuenta, name='eliminar_cuenta'),
    path('cuenta/eliminar/confirmar/', confirmar_eliminacion_cuenta, name='confirmar_eliminacion_cuenta'),
    path('perfil/artista/', perfil_artista, name='perfil_artista'),
    path('perfil/productor/', perfil_productor, name='perfil_productor'),
    path('perfil/artista/editar/', editar_perfil, name='editar'),
    path('perfil/productor/editar_p/', editar_perfil_p, name='editar_p'),
    path('perfil/productor/upload/', upload_file, name='upload_file'),
    path('catalogo/', catalogo, name='catalogo'),
    path('perfiles/<str:username>/', perfil2, name='perfil2'),
    path('perfil_artista/<str:username>/', perfil_artista1, name='perfil_artista1'),
    path('perfil_productor/<str:username>/', perfil_productor1, name='perfil_productor1'),
    path('detalle/<int:track_id>/', detalle_track, name='detalle'),

    # Reproducción del audio a través de Django.
    path(
        'track/<int:track_id>/reproducir/',
        reproducir_track,
        name='reproducir_track'
    ),
    path(
        'track/<int:track_id>/preview/',
        reproducir_preview_track,
        name='reproducir_preview_track'
    ),

    path('detalle/<int:track_id>/descargar/', descargar_track, name='descargar_track'),
    path('agregar_comentario/<int:track_id>/', agregar_comentario, name='agregar_comentario'),
    path('comentario/eliminar/<int:comentario_id>/', eliminar_comentario, name='eliminar_comentario'),
    path('carrito/', carrito, name='carrito'),
    path('carrito/agregar/<int:track_id>/', agregar_al_carrito, name='agregar_al_carrito'),
    path('carrito/eliminar/<int:venta_id>/', eliminar_del_carrito, name='eliminar_del_carrito'),
    path('dar_like/<int:track_id>/', dar_like, name='dar_like'),

    # Recuperación segura de contraseña por correo + token de un solo uso.
    path('recuperar/', recuperar_contrasena, name='recuperar_contrasena'),
    path('recuperar/enviado/', auth_views.PasswordResetDoneView.as_view(
        template_name='app/password_reset_done.html'
    ), name='beatcloud_password_reset_done'),
    path('recuperar/<uidb64>/<token>/', BeatsCloudPasswordResetConfirmView.as_view(
        template_name='app/password_reset_confirm.html',
        success_url='/recuperar/completado/'
    ), name='beatcloud_password_reset_confirm'),
    path('recuperar/completado/', auth_views.PasswordResetCompleteView.as_view(
        template_name='app/password_reset_complete.html'
    ), name='beatcloud_password_reset_complete'),
    path('recuperar/success/', recuperar_contrasena_success, name='recuperar_contrasena_success'),

    path('eliminar-del-carrito/<int:venta_id>/', eliminar_del_carrito, name='eliminar_del_carrito'),
    path('pago/', pago, name='pago'),
    path(
        'pago/cancelar/<int:transaction_id>/',
        cancelar_pago_pendiente,
        name='cancelar_pago_pendiente'
    ),
    path('pago/cancelado/', cancelado, name='cancelado'),
    path('pago/exito/', exito, name='exito'),
    path('pago/exito-carrito/', exito_carrito, name='exito_carrito'),
    path('usuarios/', catalogo_usuarios, name='catalogo_usuarios'),
    path('ingresar-suscripcion/', ingresar_suscripcion_view, name='ingresar_suscripcion'),
    path('editar_track/<int:track_id>/', editar_track, name='editar_track'),
    path('eliminar_track/<int:track_id>/', eliminar_track, name='eliminar_track'),
    path('suscripcion/<int:suscripcion_id>/', realizar_pago, name='realizar_pago'),
    path('sobre_nosotros/', sobre_nosotros, name='sobre_nosotros'),
]

# API JSON para el frontend React.
from . import api_shim
urlpatterns += api_shim.urlpatterns


# Integracion R2 protegida por R2_UPLOADS_ENABLED.
# La subida tradicional permanece sin modificaciones.
from django.urls import path as _r2_path
from .r2_upload_http import (
    r2_finalize_upload_api as _r2_finalize_upload_api,
)
from .r2_stems import r2_stems_download_api as _r2_stems_download_api

urlpatterns += [
    _r2_path(
        "api/r2/finalize/",
        _r2_finalize_upload_api,
        name="r2_finalize_upload",
    ),
]

urlpatterns += [
    _r2_path(
        "api/track/<int:track_id>/stems/",
        _r2_stems_download_api,
        name="api_download_stems",
    ),
]

# D7: comprobante privado del retorno Webpay.
from .webpay_spa_return import webpay_receipt_api

urlpatterns += [
    path(
        "api/webpay/receipt/",
        webpay_receipt_api,
        name="api_webpay_receipt",
    ),
]


# Reportes privados de incumplimiento de suscripciones.
from .subscription_reports_api import subscription_reports_api

urlpatterns += [
    path(
        "api/subscription-reports/",
        subscription_reports_api,
        name="api_subscription_reports",
    ),
]


# DDPB-62: cotizaciones privadas de suscripciones.
from .subscription_payments_api import subscription_quote_api

urlpatterns += [
    path(
        "api/subscription-payments/quote/",
        subscription_quote_api,
        name="api_subscription_quote",
    ),
]


# DDPB-62: recuperacion privada de pagos.
from .subscription_recovery_api import subscription_recover_api

urlpatterns += [
    path(
        "api/subscription-payments/recover/",
        subscription_recover_api,
        name="api_subscription_recover",
    ),
]


# DDPB-62: historial y comprobantes privados.
from .subscription_history_api import (
    subscription_history_api,
    subscription_receipt_api,
    subscription_received_api,
)

urlpatterns += [
    path(
        "api/subscription-payments/history/",
        subscription_history_api,
        name="api_subscription_history",
    ),
    path(
        "api/subscription-payments/receipt/",
        subscription_receipt_api,
        name="api_subscription_receipt",
    ),
    path(
        "api/subscription-contracts/received/",
        subscription_received_api,
        name="api_subscription_received",
    ),
]


# Descargos privados de productores.
from .subscription_defenses_api import subscription_defenses_api

urlpatterns += [
    path("api/subscription-defenses/", subscription_defenses_api, name="api_subscription_defenses"),
]


# Aceptacion privada de condiciones de responsabilidad del productor.
from .subscription_penalty_policy import subscription_penalty_policy_api

urlpatterns += [
    path("api/subscription-penalty-policy/", subscription_penalty_policy_api, name="api_subscription_penalty_policy"),
]

from .subscription_obligations_api import subscription_obligations_api
urlpatterns += [path("api/subscription-obligations/", subscription_obligations_api, name="api_subscription_obligations")]

from .subscription_economic_evidence_api import subscription_economic_evidence_api
urlpatterns += [path("api/subscription-economic-evidence/", subscription_economic_evidence_api, name="api_subscription_economic_evidence")]

from .subscription_fine_payments_api import (
    subscription_fine_payments_api, subscription_fine_return_api,
    subscription_fine_confirm_api, subscription_fine_recover_api,
)
urlpatterns += [
    path("api/subscription-fine-payments/", subscription_fine_payments_api, name="api_subscription_fine_payments"),
    path("api/subscription-fine-payments/return/", subscription_fine_return_api, name="api_subscription_fine_return"),
    path("api/subscription-fine-payments/confirm/", subscription_fine_confirm_api, name="api_subscription_fine_confirm"),
    path("api/subscription-fine-payments/recover/", subscription_fine_recover_api, name="api_subscription_fine_recover"),
]
