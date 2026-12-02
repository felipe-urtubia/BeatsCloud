from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion

FORWARD = "CREATE FUNCTION beatscloud_academic_refund_request_guard()\nRETURNS trigger LANGUAGE plpgsql AS $guard$\nBEGIN\n    IF TG_OP <> 'INSERT' THEN\n        RAISE EXCEPTION 'Academic refund request is immutable' USING ERRCODE='23514';\n    END IF;\n    PERFORM 1 FROM app_subscriptionreport WHERE id=NEW.report_id FOR UPDATE;\n    PERFORM 1 FROM app_paymentorder WHERE id=NEW.order_id FOR UPDATE;\n    IF NOT EXISTS (\n        SELECT 1 FROM app_subscriptionreport r\n        JOIN app_subscriptionbreachdecision d ON d.report_id=r.id\n        JOIN app_paymentorder o ON o.id=r.payment_order_id\n        JOIN app_paymentattempt a ON a.id=o.sandbox_completed_attempt_id AND a.order_id=o.id\n        JOIN app_usuario u ON u.__USER_PK__=r.artist_id AND u.user_id=o.buyer_id\n        JOIN app_usuario p ON p.__USER_PK__=r.producer_id\n        JOIN app_suscripcion s ON s.__PLAN_PK__=r.subscription_id AND s.user_id=p.__USER_PK__\n        JOIN auth_user actor ON actor.id=NEW.approved_by_id\n        WHERE r.id=NEW.report_id AND o.id=NEW.order_id AND r.payment_id IS NULL\n          AND r.status='RESOLVED' AND d.decided_by_id=r.reviewed_by_id\n          AND r.reviewed_at IS NOT NULL AND r.reviewed_at <= NEW.created_at\n          AND length(btrim(r.resolution)) BETWEEN 20 AND 2000\n          AND length(btrim(d.defense_review_note)) BETWEEN 20 AND 2000\n          AND actor.is_active AND actor.is_staff AND actor.is_superuser\n          AND actor.id NOT IN (u.user_id,p.user_id) AND u.tipo_usu=1 AND p.tipo_usu=2\n          AND o.kind='SUBSCRIPTION' AND o.status='TEST_COMPLETED' AND o.subscription_id=r.subscription_id\n          AND o.commercial_fulfilled_at IS NULL AND o.commercial_fulfilled_attempt_id IS NULL\n          AND o.currency='CLP' AND a.provider='PAYPAL' AND a.environment='TEST'\n          AND a.currency='USD' AND a.status='CAPTURED'\n          AND a.exchange_rate_clp_per_usd BETWEEN 1 AND 100000\n          AND a.amount_minor=round(o.amount_clp::numeric * 100 / NULLIF(a.exchange_rate_clp_per_usd,0))\n          AND o.created_at<=a.capture_verified_at AND a.capture_verified_at<=o.sandbox_completed_at\n          AND o.sandbox_completed_at<=r.created_at AND NEW.created_at<=clock_timestamp()\n          AND NEW.amount_clp=o.amount_clp AND NEW.amount_minor=a.amount_minor\n    ) THEN\n        RAISE EXCEPTION 'Invalid academic refund request evidence' USING ERRCODE='23514';\n    END IF;\n    RETURN NEW;\nEND;\n$guard$;\nCREATE TRIGGER beatscloud_academic_refund_request_guard_trigger\nBEFORE INSERT OR UPDATE OR DELETE ON app_academicsubscriptionrefundrequest\nFOR EACH ROW EXECUTE FUNCTION beatscloud_academic_refund_request_guard();\n"


def install(apps, schema_editor):
    user_pk = schema_editor.quote_name(apps.get_model("app", "Usuario")._meta.pk.column)
    plan_pk = schema_editor.quote_name(apps.get_model("app", "Suscripcion")._meta.pk.column)
    schema_editor.execute(FORWARD.replace("__USER_PK__", user_pk).replace("__PLAN_PK__", plan_pk))


def uninstall(apps, schema_editor):
    if apps.get_model("app", "AcademicSubscriptionRefundRequest").objects.using(schema_editor.connection.alias).exists():
        raise RuntimeError("Academic refund requests exist; explicit archival required.")
    schema_editor.execute("DROP TRIGGER beatscloud_academic_refund_request_guard_trigger ON app_academicsubscriptionrefundrequest; DROP FUNCTION beatscloud_academic_refund_request_guard();")


class Migration(migrations.Migration):
    dependencies = [("app", "0070_academic_subscription_report_origin"), migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [migrations.CreateModel(name="AcademicSubscriptionRefundRequest", fields=[
        ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
        ("report", models.OneToOneField(to="app.subscriptionreport", on_delete=django.db.models.deletion.PROTECT, related_name="academic_refund_request", editable=False)),
        ("order", models.OneToOneField(to="app.paymentorder", on_delete=django.db.models.deletion.PROTECT, related_name="academic_refund_request", editable=False)),
        ("approved_by", models.ForeignKey(to=settings.AUTH_USER_MODEL, on_delete=django.db.models.deletion.PROTECT, related_name="academic_refund_requests", editable=False)),
        ("amount_clp", models.PositiveBigIntegerField(editable=False)),
        ("amount_minor", models.PositiveBigIntegerField(editable=False)),
        ("created_at", models.DateTimeField(auto_now_add=True)),
    ], options={"constraints": [models.CheckConstraint(condition=models.Q(amount_clp__gte=1, amount_clp__lte=99999999, amount_minor__gte=1, amount_minor__lte=999999999999), name="academic_refund_request_amounts_valid")]}), migrations.RunPython(install, uninstall)]
