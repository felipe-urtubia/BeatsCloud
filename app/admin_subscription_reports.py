"""Administracion privada de reportes de suscripciones."""

import json

from django import forms
from django.contrib import admin
from django.core.exceptions import PermissionDenied
from django.db import connection, transaction
from django.utils import timezone
from django.utils.html import format_html

from .models import SubscriptionReport, SubscriptionReportDefense, SubscriptionBreachDecision
from .subscription_report_origin import report_snapshot


Status = SubscriptionReport.Status


TERMINAL_STATUSES = {
    Status.RESOLVED,
    Status.DISMISSED,
}


ALLOWED_TRANSITIONS = {
    Status.OPEN: {Status.IN_REVIEW},
    Status.IN_REVIEW: {
        Status.RESOLVED,
        Status.DISMISSED,
    },
    Status.RESOLVED: set(),
    Status.DISMISSED: set(),
}


def can_moderate(request, obj=None):

    user = request.user

    if not (
        user.is_authenticated
        and user.is_active
        and user.is_staff
        and user.is_superuser
    ):
        return False

    if obj is not None:

        if user.pk in {
            obj.artist.user_id,
            obj.producer.user_id,
        }:
            return False

    return True


def validate_transition(previous, target, resolution):

    if previous in TERMINAL_STATUSES:
        raise forms.ValidationError(
            "El reporte ya esta finalizado."
        )

    if (
        target != previous
        and target not in ALLOWED_TRANSITIONS.get(
            previous, set()
        )
    ):
        raise forms.ValidationError(
            "Transicion de estado no permitida."
        )

    if target in TERMINAL_STATUSES:

        if not 20 <= len(resolution) <= 2000:
            raise forms.ValidationError(
                "La resolucion debe contener entre "
                "20 y 2000 caracteres."
            )

    elif resolution:
        raise forms.ValidationError(
            "La resolucion se registra al finalizar el reporte."
        )


class SubscriptionReportAdminForm(forms.ModelForm):

    confirm_breach = forms.BooleanField(
        required=False,
        label="Confirmar incumplimiento comprobado",
        help_text="Registra una decision explicita. No cobra multas ni devuelve dinero.",
    )
    defense_review_note = forms.CharField(
        required=False, max_length=2000,
        label="Revision de descargos y oportunidad de respuesta",
        widget=forms.Textarea(attrs={"rows": 4}),
        help_text=("Describe los antecedentes revisados. Si no hubo descargo, "
                   "documenta la notificacion y la oportunidad razonable de responder."),
    )

    class Meta:
        model = SubscriptionReport
        fields = (
            "status",
            "resolution",
            "confirm_breach",
            "defense_review_note",
        )

    def clean(self):

        cleaned = super().clean()

        target = cleaned.get("status")

        if target is None or "resolution" not in cleaned:
            return cleaned

        resolution = (
            cleaned.get("resolution") or ""
        ).strip()

        validate_transition(
            self.instance.status,
            target,
            resolution,
        )

        confirm = cleaned.get("confirm_breach", False)
        note = (cleaned.get("defense_review_note") or "").strip()
        if confirm:
            if self.instance.status != Status.IN_REVIEW or target != Status.RESOLVED:
                raise forms.ValidationError(
                    "La confirmacion requiere un reporte en revision que se resuelve."
                )
            if not 20 <= len(note) <= 2000 or chr(0) in note:
                raise forms.ValidationError(
                    "Documenta la revision de descargos y oportunidad de respuesta (20 a 2000 caracteres)."
                )
        elif note:
            raise forms.ValidationError(
                "La nota de descargos requiere una confirmacion explicita."
            )
        cleaned["defense_review_note"] = note
        cleaned["resolution"] = resolution

        return cleaned


class SubscriptionReportAdmin(admin.ModelAdmin):

    form = SubscriptionReportAdminForm

    list_display = (
        "id",
        "artist",
        "producer",
        "subscription",
        "reason",
        "status",
        "created_at",
        "reviewed_at",
    )

    list_filter = (
        "status",
        "reason",
        "created_at",
    )

    search_fields = (
        "=id",
        "artist__nombre_artistico",
        "producer__nombre_artistico",
        "subscription__detalle",
    )

    list_select_related = (
        "artist__user",
        "producer__user",
        "subscription",
    )

    ordering = (
        "-created_at",
        "-pk",
    )

    list_per_page = 25

    date_hierarchy = "created_at"

    actions = ["register_obligations", "register_academic_refund_action", "confirm_academic_refund_action"]

    def _academic_refund_action(self, request, queryset, operation):
        from django.core.exceptions import ValidationError
        from django.contrib import messages
        from django.contrib.admin.helpers import ACTION_CHECKBOX_NAME
        from django.template.response import TemplateResponse
        from beatcloud.academic_sandbox_runtime import academic_runtime_ready
        from .models import AcademicSubscriptionRefundRequest
        from .paypal_academic_refund_requests import register_academic_refund_request
        from .paypal_academic_refund_confirmation import confirm_academic_refund
        ids = list(queryset.values_list("pk", flat=True)[:2])
        if len(ids) != 1 or not self.has_academic_refund_permission(request) or not academic_runtime_ready():
            self.message_user(request, "Selecciona un reporte en entorno academico autorizado.", level=messages.ERROR)
            return None
        report = queryset.select_related("payment_order").filter(pk=ids[0]).first()
        if (report is None or not can_moderate(request, report) or report.status != "RESOLVED"
            or report.payment_order_id is None or report.payment_order.status != "TEST_COMPLETED"):
            self.message_user(request, "Reporte academico resuelto requerido.", level=messages.ERROR)
            return None
        pending = AcademicSubscriptionRefundRequest.objects.filter(report_id=report.pk).first()
        if operation == "confirm" and pending is None:
            self.message_user(request, "Registra primero la solicitud academica.", level=messages.ERROR)
            return None
        action = "confirm_academic_refund_action" if operation == "confirm" else "register_academic_refund_action"
        if request.POST.get("confirm_academic_operation") != operation:
            context = {**self.admin_site.each_context(request), "opts": self.model._meta,
                       "title": "Confirmar devolucion simulada" if operation == "confirm" else "Registrar solicitud academica",
                       "report_id": report.pk, "amount_clp": report.payment_order.amount_clp,
                       "action_name": action, "operation": operation, "action_checkbox_name": ACTION_CHECKBOX_NAME}
            return TemplateResponse(request, "admin/academic_refund_confirm.html", context)
        try:
            if operation == "confirm":
                row, created = confirm_academic_refund(request_id=pending.pk, actor_id=request.user.pk)
            else:
                row, created = register_academic_refund_request(report_id=report.pk, approver_id=request.user.pk)
        except ValidationError as exc:
            self.message_user(request, "; ".join(exc.messages), level=messages.ERROR)
        else:
            self.message_user(request, f"Registro academico #{row.pk}: {'registrado' if created else 'ya existente'}. Sin movimientos de dinero.", level=messages.SUCCESS)

    @admin.action(description="Registrar solicitud de devolucion academica TEST", permissions=["academic_refund"])
    def register_academic_refund_action(self, request, queryset):
        return self._academic_refund_action(request, queryset, "register")

    @admin.action(description="Confirmar devolucion simulada TEST (sin dinero)", permissions=["academic_refund"])
    def confirm_academic_refund_action(self, request, queryset):
        return self._academic_refund_action(request, queryset, "confirm")

    def has_academic_refund_permission(self, request):
        from beatcloud.academic_sandbox_runtime import academic_runtime_ready
        return can_moderate(request) and academic_runtime_ready()



    @admin.action(description="Registrar multa y devolucion pendientes", permissions=["register_obligations"])
    def register_obligations(self, request, queryset):
        from django.core.exceptions import ValidationError
        from django.contrib import messages
        from django.contrib.admin.helpers import ACTION_CHECKBOX_NAME
        from django.template.response import TemplateResponse
        from .paypal_subscription_breach_obligations import register_report_obligations
        ids = list(queryset.values_list("pk", flat=True)[:2])
        if len(ids) != 1 or not self.has_register_obligations_permission(request):
            self.message_user(request, "Selecciona exactamente un reporte autorizado.", level=messages.ERROR)
            return None
        if request.POST.get("confirm_obligations") != "yes":
            context = {**self.admin_site.each_context(request),
                       "title": "Confirmar registro de obligaciones pendientes",
                       "report_id": ids[0], "action_checkbox_name": ACTION_CHECKBOX_NAME,
                       "opts": self.model._meta}
            return TemplateResponse(request, "admin/subscription_obligations_confirm.html", context)
        try:
            row, created = register_report_obligations(report_id=ids[0], approver_id=request.user.pk)
        except ValidationError as exc:
            self.message_user(request, "; ".join(exc.messages), level=messages.ERROR)
        else:
            self.message_user(request, f"Resolucion #{row.pk}: {'registrada' if created else 'ya existente'}. Sin movimientos de dinero.", level=messages.SUCCESS)

    def has_register_obligations_permission(self, request):
        return can_moderate(request)


    readonly_fields = (
        "id",
        "artist",
        "producer",
        "subscription",
        "reason",
        "description",
        "producer_defense",
        "breach_decision_details",
        "contract_details",
        "payment_details",
        "reviewed_by",
        "reviewed_at",
        "created_at",
        "updated_at",
    )

    fieldsets = (
        (
            "Identificacion del reporte",
            {
                "fields": (
                    "id",
                    "artist",
                    "producer",
                    "subscription",
                    "created_at",
                ),
            },
        ),
        (
            "Incumplimiento informado",
            {
                "fields": (
                    "reason",
                    "description",
                    "producer_defense",
                ),
            },
        ),
        (
            "Antecedentes de contratacion",
            {
                "fields": (
                    "contract_details",
                    "payment_details",
                ),
            },
        ),
        (
            "Gestion administrativa",
            {
                "fields": (
                    "status",
                    "resolution",
                    "confirm_breach",
                    "defense_review_note",
                    "breach_decision_details",
                    "reviewed_by",
                    "reviewed_at",
                    "updated_at",
                ),
                "description": (
                    "La resolucion sera visible para "
                    "el artista. No incluyas claves, "
                    "tokens ni datos personales innecesarios."
                ),
            },
        ),
    )

    def get_fieldsets(self, request, obj=None):
        groups = super().get_fieldsets(request, obj)
        if obj is not None and obj.status == Status.IN_REVIEW and self.has_change_permission(request, obj):
            return groups
        return tuple(
            (title, {**options, "fields": tuple(
                f for f in options["fields"]
                if f not in {"confirm_breach", "defense_review_note"}
            )})
            for title, options in groups
        )

    @admin.display(description="Decision de incumplimiento")
    def breach_decision_details(self, obj):
        decision = getattr(obj, "breach_decision", None)
        if decision is None:
            return "Sin confirmacion explicita de incumplimiento."
        return format_html(
            '<p>Incumplimiento confirmado | {} | Administrador #{}</p><p>Descargo registrado: {}</p><div style="white-space:pre-wrap">{}</div>',
            decision.created_at.isoformat(), decision.decided_by_id,
            "Si" if decision.defense_present else "No",
            decision.defense_review_note,
        )

    def has_module_permission(self, request):

        return can_moderate(request)

    def has_view_permission(self, request, obj=None):

        return can_moderate(request, obj)

    def has_change_permission(self, request, obj=None):

        if not can_moderate(request, obj):
            return False

        if obj is not None:

            if obj.status in TERMINAL_STATUSES:
                return False

        return True

    def has_add_permission(self, request):

        return False

    def has_delete_permission(self, request, obj=None):

        return False

    def delete_model(self, request, obj):

        raise PermissionDenied(
            "No se permite eliminar reportes."
        )

    def delete_queryset(self, request, queryset):

        raise PermissionDenied(
            "No se permite eliminar reportes."
        )

    def get_queryset(self, request):

        qs = super().get_queryset(request)

        if not can_moderate(request):
            return qs.none()

        return (
            qs.exclude(
                artist__user_id=request.user.pk
            )
            .exclude(
                producer__user_id=request.user.pk
            )
        )

    def get_object(self, request, object_id, from_field=None):

        obj = super().get_object(
            request,
            object_id,
            from_field,
        )

        if obj is None:
            return None

        if (
            request.method == "POST"
            and connection.in_atomic_block
        ):

            return (
                self.get_queryset(request)
                .select_for_update(of=("self",))
                .filter(pk=obj.pk)
                .first()
            )

        return obj

    @admin.display(description="Descargo del productor")
    def producer_defense(self, obj):
        defense = getattr(obj, "defense", None)
        if defense is None:
            return "No se ha presentado un descargo."
        return format_html(
            '<div style="white-space:pre-wrap">{}</div><p>{}</p>',
            defense.description,
            defense.created_at.isoformat(),
        )

    @admin.display(description="Contrato original")

    def contract_details(self, obj):

        snapshot = report_snapshot(obj)

        if not isinstance(snapshot, dict) or not snapshot:

            return (
                "No existe un contrato historico disponible."
            )

        allowed = (
            "detalle",
            "descripcion",
            "beneficios",
            "precio",
            "duracion_cantidad",
            "duracion_unidad",
        )

        details = {
            key: snapshot[key]
            for key in allowed
            if key in snapshot
        }

        if not details:
            return "Detalles historicos no disponibles."

        return format_html(
            '<pre style="white-space:pre-wrap">{}</pre>',
            json.dumps(
                details,
                ensure_ascii=False,
                indent=2,
            ),
        )

    @admin.display(description="Pago asociado")

    def payment_details(self, obj):

        if obj.payment_order_id is not None:
            order = obj.payment_order
            if order.status == "TEST_COMPLETED":
                return format_html(
                    "PayPal Sandbox TEST | {} CLP ficticios | Estado: {} | Entrega: {} | ID interno: {} | Sin validez comercial",
                    order.amount_clp, order.get_status_display(),
                    order.sandbox_completed_at or "No disponible", order.public_id,
                )
            return format_html(
                "PayPal | {} CLP | Estado: {} | Entrega: {} | ID interno: {}",
                order.amount_clp, order.get_status_display(),
                order.commercial_fulfilled_at or "No disponible", order.public_id,
            )
        payment = obj.payment

        return format_html(
            "{} CLP | Estado: {} | Entrega: {} | ID interno: {}",
            payment.amount,
            payment.get_status_display(),
            payment.fulfilled_at or "No disponible",
            payment.pk,
        )

    @transaction.atomic

    def save_model(self, request, obj, form, change):

        if not change or not obj.pk:
            raise PermissionDenied(
                "No se permite crear reportes administrativos."
            )

        current = (
            SubscriptionReport.objects
            .select_for_update(of=("self",))
            .get(pk=obj.pk)
        )

        if not self.has_change_permission(
            request,
            current,
        ):
            raise PermissionDenied(
                "No puedes modificar este reporte."
            )

        resolution = (
            obj.resolution or ""
        ).strip()

        try:

            validate_transition(
                current.status,
                obj.status,
                resolution,
            )

        except forms.ValidationError as exc:

            raise PermissionDenied(
                "Cambio de estado no autorizado."
            ) from exc

        confirm = form.cleaned_data.get("confirm_breach", False)
        note = (form.cleaned_data.get("defense_review_note") or "").strip()
        if confirm and (
            current.status != Status.IN_REVIEW
            or obj.status != Status.RESOLVED
            or not 20 <= len(note) <= 2000
            or chr(0) in note
        ):
            raise PermissionDenied("Confirmacion de incumplimiento no autorizada.")
        if not confirm and note:
            raise PermissionDenied("Nota sin confirmacion explicita.")

        if (
            current.status == obj.status
            and current.resolution == resolution
        ):
            return

        current.status = obj.status
        current.resolution = resolution

        current.reviewed_by = request.user
        current.reviewed_at = timezone.now()

        current.save(
            update_fields=[
                "status",
                "resolution",
                "reviewed_by",
                "reviewed_at",
                "updated_at",
            ]
        )

        if confirm:
            SubscriptionBreachDecision.objects.create(
                report=current,
                decided_by=request.user,
                defense_review_note=note,
                defense_present=SubscriptionReportDefense.objects.filter(report_id=current.pk).exists(),
            )

        obj.refresh_from_db()
