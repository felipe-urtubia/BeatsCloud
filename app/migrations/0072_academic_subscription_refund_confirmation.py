from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion

FORWARD = "CREATE FUNCTION beatscloud_academic_refund_confirmation_guard()\nRETURNS trigger LANGUAGE plpgsql AS $guard$\nBEGIN\n    IF TG_OP <> 'INSERT' THEN\n        RAISE EXCEPTION 'Academic refund confirmation is immutable' USING ERRCODE='23514';\n    END IF;\n    IF NOT EXISTS (\n        SELECT 1 FROM app_academicsubscriptionrefundrequest q\n        JOIN app_subscriptionreport r ON r.id=q.report_id\n        JOIN app_subscriptionbreachdecision d ON d.report_id=r.id\n        JOIN app_paymentorder o ON o.id=q.order_id AND o.id=r.payment_order_id\n        JOIN app_paymentattempt a ON a.id=o.sandbox_completed_attempt_id AND a.order_id=o.id\n        JOIN app_usuario u ON u.__USER_PK__=r.artist_id AND u.user_id=o.buyer_id\n        JOIN app_usuario p ON p.__USER_PK__=r.producer_id\n        JOIN app_suscripcion s ON s.__PLAN_PK__=r.subscription_id AND s.user_id=p.__USER_PK__\n        JOIN auth_user actor ON actor.id=NEW.confirmed_by_id\n        WHERE q.id=NEW.request_id AND r.payment_id IS NULL\n          AND r.status='RESOLVED' AND d.decided_by_id=r.reviewed_by_id\n          AND r.reviewed_at IS NOT NULL AND r.reviewed_at<=q.created_at\n          AND length(btrim(r.resolution)) BETWEEN 20 AND 2000\n          AND length(btrim(d.defense_review_note)) BETWEEN 20 AND 2000\n          AND actor.is_active AND actor.is_staff AND actor.is_superuser\n          AND actor.id NOT IN (u.user_id,p.user_id) AND u.tipo_usu=1 AND p.tipo_usu=2\n          AND o.kind='SUBSCRIPTION' AND o.status='TEST_COMPLETED' AND o.subscription_id=r.subscription_id\n          AND o.commercial_fulfilled_at IS NULL AND o.commercial_fulfilled_attempt_id IS NULL\n          AND o.currency='CLP' AND a.provider='PAYPAL' AND a.environment='TEST'\n          AND a.currency='USD' AND a.status='CAPTURED'\n          AND q.amount_clp=o.amount_clp AND q.amount_minor=a.amount_minor\n          AND a.exchange_rate_clp_per_usd BETWEEN 1 AND 100000\n          AND a.amount_minor=round(o.amount_clp::numeric * 100 / NULLIF(a.exchange_rate_clp_per_usd,0))\n          AND o.created_at<=a.capture_verified_at AND a.capture_verified_at<=o.sandbox_completed_at\n          AND o.sandbox_completed_at<=r.created_at AND q.created_at<=NEW.created_at\n          AND NEW.created_at<=clock_timestamp()\n    ) THEN\n        RAISE EXCEPTION 'Invalid academic refund confirmation evidence' USING ERRCODE='23514';\n    END IF;\n    RETURN NEW;\nEND;\n$guard$;\nCREATE TRIGGER beatscloud_academic_refund_confirmation_guard_trigger\nBEFORE INSERT OR UPDATE OR DELETE ON app_academicsubscriptionrefundconfirmation\nFOR EACH ROW EXECUTE FUNCTION beatscloud_academic_refund_confirmation_guard();\n"

def install(apps, schema_editor):
    user_pk = schema_editor.quote_name(apps.get_model("app", "Usuario")._meta.pk.column)
    plan_pk = schema_editor.quote_name(apps.get_model("app", "Suscripcion")._meta.pk.column)
    schema_editor.execute(FORWARD.replace("__USER_PK__", user_pk).replace("__PLAN_PK__", plan_pk))


def uninstall(apps, schema_editor):
    if apps.get_model("app", "AcademicSubscriptionRefundConfirmation").objects.using(schema_editor.connection.alias).exists():
        raise RuntimeError("Academic confirmations exist; explicit archival required.")
    schema_editor.execute("DROP TRIGGER beatscloud_academic_refund_confirmation_guard_trigger ON app_academicsubscriptionrefundconfirmation; DROP FUNCTION beatscloud_academic_refund_confirmation_guard();")


class Migration(migrations.Migration):
    dependencies = [("app", "0071_academic_subscription_refund_request"), migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(name="AcademicSubscriptionRefundConfirmation", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("request", models.OneToOneField(to="app.academicsubscriptionrefundrequest", on_delete=django.db.models.deletion.PROTECT, related_name="confirmation", editable=False)),
            ("confirmed_by", models.ForeignKey(to=settings.AUTH_USER_MODEL, on_delete=django.db.models.deletion.PROTECT, related_name="academic_refund_confirmations", editable=False)),
            ("created_at", models.DateTimeField(auto_now_add=True)),
        ]),
        migrations.RunPython(install, uninstall),
    ]
