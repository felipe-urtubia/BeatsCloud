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


# DDPB-90: private development-only PayPal Sandbox API.
from django.urls import path as _ddpb90_path
from . import paypal_payments_api as _ddpb90_paypal

urlpatterns += [
    _ddpb90_path(
        "api/payments/paypal/availability/",
        _ddpb90_paypal.availability_api,
        name="api_ddpb90_paypal_availability",
    ),
    _ddpb90_path(
        "api/payments/paypal/orders/",
        _ddpb90_paypal.reserve_order_api,
        name="api_ddpb90_paypal_reserve",
    ),
    _ddpb90_path(
        "api/payments/paypal/orders/<uuid:order_id>/",
        _ddpb90_paypal.order_status_api,
        name="api_ddpb90_paypal_status",
    ),
    _ddpb90_path(
        "api/payments/paypal/orders/<uuid:order_id>/cancel/",
        _ddpb90_paypal.cancel_order_api,
        name="api_ddpb90_paypal_cancel",
    ),
    _ddpb90_path(
        "api/payments/paypal/orders/<uuid:order_id>/quote/",
        _ddpb90_paypal.quote_api,
        name="api_ddpb90_paypal_quote",
    ),
    _ddpb90_path(
        "api/payments/paypal/orders/<uuid:order_id>/start/",
        _ddpb90_paypal.start_api,
        name="api_ddpb90_paypal_start",
    ),
    _ddpb90_path(
        "api/payments/paypal/attempts/<uuid:attempt_id>/confirm/",
        _ddpb90_paypal.confirm_api,
        name="api_ddpb90_paypal_confirm",
    ),
    _ddpb90_path(
        "api/payments/paypal/attempts/<uuid:attempt_id>/recover/",
        _ddpb90_paypal.recover_api,
        name="api_ddpb90_paypal_recover",
    ),
]


# DDPB-90: close a verified Sandbox order without delivery.
urlpatterns += [
    _ddpb90_path(
        "api/payments/paypal/attempts/<uuid:attempt_id>/complete/",
        _ddpb90_paypal.complete_api,
        name="api_ddpb90_paypal_complete",
    ),
]

# DDPB-90: private PayPal subscription records (read-only).
from django.urls import path as _ddpb90_subscription_path
from . import paypal_subscription_records_api as _ddpb90_subscription_records

urlpatterns += [
    _ddpb90_subscription_path(
        "api/payments/paypal/subscriptions/history/",
        _ddpb90_subscription_records.history_api,
        name="api_ddpb90_paypal_subscription_history",
    ),
    _ddpb90_subscription_path(
        "api/payments/paypal/subscriptions/<uuid:order_id>/receipt/",
        _ddpb90_subscription_records.receipt_api,
        name="api_ddpb90_paypal_subscription_receipt",
    ),
]

# DDPB-90: private LIVE checkout routes; independent of Sandbox.
from django.urls import path as _ddpb90_live_path
from . import paypal_live_api as _ddpb90_live

urlpatterns += [
    _ddpb90_live_path("api/payments/paypal/live/availability/", _ddpb90_live.availability_api, name="api_ddpb90_live_availability"),
    _ddpb90_live_path("api/payments/paypal/live/orders/", _ddpb90_live.reserve_api, name="api_ddpb90_live_reserve"),
    _ddpb90_live_path("api/payments/paypal/live/orders/<uuid:order_id>/", _ddpb90_live.status_api, name="api_ddpb90_live_status"),
    _ddpb90_live_path("api/payments/paypal/live/orders/<uuid:order_id>/cancel/", _ddpb90_live.cancel_api, name="api_ddpb90_live_cancel"),
    _ddpb90_live_path("api/payments/paypal/live/orders/<uuid:order_id>/quote/", _ddpb90_live.quote_api, name="api_ddpb90_live_quote"),
    _ddpb90_live_path("api/payments/paypal/live/orders/<uuid:order_id>/start/", _ddpb90_live.start_api, name="api_ddpb90_live_start"),
    _ddpb90_live_path("api/payments/paypal/live/attempts/<uuid:attempt_id>/confirm/", _ddpb90_live.confirm_api, name="api_ddpb90_live_confirm"),
    _ddpb90_live_path("api/payments/paypal/live/attempts/<uuid:attempt_id>/recover/", _ddpb90_live.recover_api, name="api_ddpb90_live_recover"),
]

# DDPB-90: private LIVE economic operation routes.
from . import paypal_live_obligations_api as _ddpb90_economic

urlpatterns += [
    _ddpb90_live_path("api/payments/paypal/live/economics/fines/obligations/<int:obligation_id>/state/", _ddpb90_economic.fine_state_api, name="api_ddpb90_live_economic_fine_state"),
    _ddpb90_live_path("api/payments/paypal/live/economics/fines/obligations/<int:obligation_id>/quote/", _ddpb90_economic.fine_quote_api, name="api_ddpb90_live_economic_fine_quote"),
    _ddpb90_live_path("api/payments/paypal/live/economics/fines/reservations/<int:reservation_id>/accept/", _ddpb90_economic.fine_accept_api, name="api_ddpb90_live_economic_fine_accept"),
    _ddpb90_live_path("api/payments/paypal/live/economics/fines/intents/<int:intent_id>/start/", _ddpb90_economic.fine_start_api, name="api_ddpb90_live_economic_fine_start"),
    _ddpb90_live_path("api/payments/paypal/live/economics/fines/orders/<int:order_id>/confirm/", _ddpb90_economic.fine_confirm_api, name="api_ddpb90_live_economic_fine_confirm"),
    _ddpb90_live_path("api/payments/paypal/live/economics/fines/orders/<int:order_id>/recover/", _ddpb90_economic.fine_recover_api, name="api_ddpb90_live_economic_fine_recover"),
    _ddpb90_live_path("api/payments/paypal/live/economics/refunds/obligations/<int:obligation_id>/reserve/", _ddpb90_economic.refund_reserve_api, name="api_ddpb90_live_economic_refund_reserve"),
    _ddpb90_live_path("api/payments/paypal/live/economics/refunds/reservations/<int:reservation_id>/process/", _ddpb90_economic.refund_process_api, name="api_ddpb90_live_economic_refund_process"),
    _ddpb90_live_path("api/payments/paypal/live/economics/refunds/reservations/<int:reservation_id>/recover/", _ddpb90_economic.refund_recover_api, name="api_ddpb90_live_economic_refund_recover"),
]

# DDPB-90 local DEMO evidence and synthetic audio (never commercial delivery).
from . import paypal_demo_delivery as _ddpb90_demo_delivery
urlpatterns += [
    path('api/payments/paypal/demo/receipts/', _ddpb90_demo_delivery.receipts_api, name='api_ddpb90_demo_receipts'),
    path('api/payments/paypal/demo/receipts/<uuid:order_id>/tracks/<int:track_id>/download/', _ddpb90_demo_delivery.download_api, name='api_ddpb90_demo_download'),
]

# DDPB90 academic TEST history; no commercial receipt or provider call.
from . import paypal_academic_receipts_api as _academic_receipts
urlpatterns += [path('api/payments/paypal/academic/receipts/', _academic_receipts.receipts_api, name='api_ddpb90_academic_receipts')]
urlpatterns += [path('api/payments/paypal/academic/producer-receipts/', _academic_receipts.producer_receipts_api, name='api_ddpb90_academic_producer_receipts')]

from .paypal_academic_refund_tracking import academic_refunds_api
urlpatterns += [path('api/payments/paypal/academic/refunds/', academic_refunds_api, name='api_ddpb90_academic_refunds')]
