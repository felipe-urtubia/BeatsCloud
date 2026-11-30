"""Read-only economic records; controlled TEST refund actions."""
from django.contrib import admin, messages
from django.contrib.admin.helpers import ACTION_CHECKBOX_NAME
from django.core.exceptions import ValidationError
from django.template.response import TemplateResponse

from .auth_backends import BeatsCloudModelBackend
from .subscription_refund_gateway import (
    process_webpay_test_refund, reconcile_webpay_test_refund,
)


class SubscriptionBreachResolutionAdmin(admin.ModelAdmin):
    list_display = ("id", "report_number", "payment_number", "fine_amount_clp",
                    "fine_status", "refund_amount_clp", "refund_status", "created_at")
    list_filter = ("fine_status", "refund_status")
    ordering = ("-created_at", "-pk")
    fields = ("id", "report_number", "payment_number", "approver_number",
              "policy_reference", "fine_amount_clp", "fine_status",
              "refund_amount_clp", "refund_status", "fine_reference",
              "refund_reference", "fine_confirmed_at", "refund_confirmed_at",
              "created_at", "updated_at")
    readonly_fields = fields
    actions = ("request_test_refund", "query_test_refund")

    def _authorized(self, request):
        user = request.user
        return bool(user.is_authenticated and user.is_active and user.is_staff
                    and user.is_superuser
                    and BeatsCloudModelBackend().user_can_authenticate(user))

    def has_view_permission(self, request, obj=None):
        return self._authorized(request) and (obj is None or request.user.pk not in (
            obj.report.artist.user_id, obj.report.producer.user_id))

    def has_module_permission(self, request):
        return self._authorized(request)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def get_queryset(self, request):
        qs = super().get_queryset(request).select_related("report__artist", "report__producer")
        if not self._authorized(request):
            return qs.none()
        return qs.exclude(report__artist__user_id=request.user.pk).exclude(
            report__producer__user_id=request.user.pk)

    @admin.display(description="Reporte", ordering="report_id")
    def report_number(self, obj):
        return obj.report_id

    @admin.display(description="Pago", ordering="payment_id")
    def payment_number(self, obj):
        return obj.payment_id

    @admin.display(description="Administrador que registro")
    def approver_number(self, obj):
        return obj.approved_by_id

    def has_refund_operation_permission(self, request):
        return self._authorized(request)

    @admin.action(description="Solicitar devolucion (solo TEST)", permissions=["refund_operation"])
    def request_test_refund(self, request, queryset):
        return self._operation(request, queryset, "request_test_refund", process_webpay_test_refund)

    @admin.action(description="Consultar devolucion (solo TEST, sin repetirla)", permissions=["refund_operation"])
    def query_test_refund(self, request, queryset):
        return self._operation(request, queryset, "query_test_refund", reconcile_webpay_test_refund)

    def _operation(self, request, queryset, action, service):
        selected = request.POST.getlist(ACTION_CHECKBOX_NAME)
        ids = list(queryset.values_list("pk", flat=True)[:2])
        if (request.method != "POST" or not self._authorized(request)
                or request.POST.get("select_across", "0") != "0"
                or len(selected) != 1 or len(ids) != 1 or selected[0] != str(ids[0])):
            self.message_user(request, "Selecciona una sola resolucion autorizada.", messages.ERROR)
            return None
        if request.POST.getlist("confirm_refund_operation") != ["yes"]:
            return TemplateResponse(request, "admin/subscription_refund_operation.html", {
                **self.admin_site.each_context(request), "opts": self.model._meta,
                "title": "Confirmar operacion Webpay TEST", "resolution_id": ids[0],
                "action_name": action, "action_checkbox_name": ACTION_CHECKBOX_NAME,
                "is_refund": action == "request_test_refund",
            })
        try:
            result = service(resolution_id=ids[0], actor_id=request.user.pk)
        except ValidationError:
            self.message_user(request, "Operacion no habilitada o no autorizada.", messages.ERROR)
        else:
            # Never render provider exceptions, credentials or raw payloads.
            if result in ("PENDING", "PROCESSING", "REVIEW_REQUIRED", "CONFIRMED"):
                self.message_user(request, f"Estado de devolucion TEST: {result}.", messages.INFO)
            else:
                self.message_user(request, "Resultado requiere revision.", messages.WARNING)
        return None
