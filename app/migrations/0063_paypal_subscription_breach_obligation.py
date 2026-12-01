import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

FORWARD = "CREATE FUNCTION beatscloud_paypal_breach_obligation_guard()\nRETURNS trigger LANGUAGE plpgsql AS $guard$\nBEGIN\n    IF TG_OP = 'DELETE' THEN\n        RAISE EXCEPTION 'PayPal obligation cannot be deleted' USING ERRCODE='23514';\n    END IF;\n    IF TG_OP = 'UPDATE' THEN\n        IF NEW IS DISTINCT FROM OLD THEN\n            RAISE EXCEPTION 'PayPal obligation is immutable' USING ERRCODE='23514';\n        END IF;\n        RETURN NEW;\n    END IF;\n    PERFORM 1 FROM app_subscriptionreport WHERE id=NEW.report_id FOR UPDATE;\n    PERFORM 1 FROM app_paymentorder WHERE id=NEW.order_id FOR UPDATE;\n    IF NOT EXISTS (\n        SELECT 1 FROM app_subscriptionreport r\n        JOIN app_subscriptionbreachdecision d ON d.report_id=r.id\n        JOIN app_paymentorder o ON o.id=r.payment_order_id\n        JOIN app_paymentattempt a ON a.id=o.commercial_fulfilled_attempt_id AND a.order_id=o.id\n        JOIN app_subscriptionpaymentcontract c ON c.order_id=o.id AND c.attempt_id=a.id\n        JOIN app_usuario u ON u.__USER_PK__=r.artist_id AND u.user_id=o.buyer_id\n        JOIN app_usuario p ON p.__USER_PK__=r.producer_id\n        JOIN app_suscripcion s ON s.__PLAN_PK__=r.subscription_id AND s.user_id=p.__USER_PK__\n        JOIN auth_user admin ON admin.id=NEW.approved_by_id\n        JOIN app_subscriptionpenaltypolicyacceptance pa ON pa.producer_id=r.producer_id\n          AND to_jsonb(pa.id)=o.subscription_snapshot->'penalty_policy'->'acceptance_id'\n        WHERE r.id=NEW.report_id AND o.id=NEW.order_id AND r.payment_id IS NULL\n          AND r.status='RESOLVED' AND d.decided_by_id=r.reviewed_by_id\n          AND r.reviewed_at IS NOT NULL AND r.reviewed_at <= NEW.created_at\n          AND length(btrim(r.resolution)) BETWEEN 20 AND 2000\n          AND length(btrim(d.defense_review_note)) BETWEEN 20 AND 2000\n          AND admin.is_active AND admin.is_staff AND admin.is_superuser\n          AND admin.id NOT IN (u.user_id,p.user_id)\n          AND o.kind='SUBSCRIPTION' AND o.status='FULFILLED' AND o.subscription_id=r.subscription_id\n          AND o.currency='CLP' AND a.provider='PAYPAL' AND a.environment='LIVE'\n          AND a.currency='USD' AND a.status='CAPTURED'\n          AND a.exchange_rate_clp_per_usd BETWEEN 1 AND 100000\n          AND o.commercial_fulfilled_at <= r.created_at\n          AND NEW.created_at <= clock_timestamp()\n          AND NEW.refund_amount_clp=o.amount_clp AND NEW.refund_amount_minor=a.amount_minor\n          AND NEW.fine_amount_clp=pa.fine_amount_clp\n          AND NEW.policy_reference=pa.version||':'||pa.digest\n          AND o.subscription_snapshot->'penalty_policy'->>'version'=pa.version\n          AND o.subscription_snapshot->'penalty_policy'->>'digest'=pa.digest\n          AND o.subscription_snapshot->'penalty_policy'->>'text'=pa.policy_text\n          AND o.subscription_snapshot->'penalty_policy'->'fine_amount_clp'=to_jsonb(pa.fine_amount_clp)\n          AND o.subscription_snapshot->'penalty_policy'->'producer_id'=to_jsonb(r.producer_id)\n          AND o.subscription_snapshot->'penalty_policy'->>'currency'='CLP'\n          AND o.subscription_snapshot->'penalty_policy'->'refund_percent'='100'::jsonb\n          AND (o.subscription_snapshot->'penalty_policy'->>'accepted_at')::timestamptz=pa.accepted_at\n          AND o.subscription_snapshot->'artist_policy_acceptance'->'buyer_id'=to_jsonb(o.buyer_id)\n          AND o.subscription_snapshot->'artist_policy_acceptance'->>'digest'=pa.digest\n          AND o.subscription_snapshot->'artist_policy_acceptance'->>'version'=pa.version\n          AND (o.subscription_snapshot->'artist_policy_acceptance'->>'accepted_at')::timestamptz BETWEEN pa.accepted_at AND o.created_at\n    ) THEN\n        RAISE EXCEPTION 'Invalid PayPal obligation evidence' USING ERRCODE='23514';\n    END IF;\n    RETURN NEW;\nEND;\n$guard$;\nCREATE TRIGGER beatscloud_paypal_breach_obligation_trigger\nBEFORE INSERT OR UPDATE OR DELETE ON app_paypalsubscriptionbreachobligation\nFOR EACH ROW EXECUTE FUNCTION beatscloud_paypal_breach_obligation_guard();\n"
REVERSE = "DROP TRIGGER beatscloud_paypal_breach_obligation_trigger ON app_paypalsubscriptionbreachobligation; DROP FUNCTION beatscloud_paypal_breach_obligation_guard();"


def install(apps, schema_editor):
    user_pk = schema_editor.quote_name(apps.get_model("app", "Usuario")._meta.pk.column)
    plan_pk = schema_editor.quote_name(apps.get_model("app", "Suscripcion")._meta.pk.column)
    schema_editor.execute(FORWARD.replace("__USER_PK__", user_pk).replace("__PLAN_PK__", plan_pk))


def uninstall(apps, schema_editor):
    if apps.get_model("app", "PayPalSubscriptionBreachObligation").objects.using(schema_editor.connection.alias).exists():
        raise RuntimeError("Obligations exist; archival migration required.")
    schema_editor.execute(REVERSE)


class Migration(migrations.Migration):
    dependencies = [("app", "0062_subscription_report_payment_origin"), migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(name="PayPalSubscriptionBreachObligation", fields=[
            ("id", models.BigAutoField(primary_key=True, serialize=False)),
            ("report", models.OneToOneField(to="app.subscriptionreport", on_delete=django.db.models.deletion.PROTECT, related_name="paypal_breach_obligation", editable=False)),
            ("order", models.OneToOneField(to="app.paymentorder", on_delete=django.db.models.deletion.PROTECT, related_name="paypal_breach_obligation", editable=False)),
            ("approved_by", models.ForeignKey(to=settings.AUTH_USER_MODEL, on_delete=django.db.models.deletion.PROTECT, related_name="paypal_breach_obligations", editable=False)),
            ("policy_reference", models.CharField(max_length=160, editable=False)),
            ("fine_amount_clp", models.PositiveBigIntegerField(editable=False)),
            ("refund_amount_clp", models.PositiveBigIntegerField(editable=False)),
            ("refund_amount_minor", models.PositiveBigIntegerField(editable=False)),
            ("created_at", models.DateTimeField(auto_now_add=True)),
        ], options={"constraints": [models.CheckConstraint(condition=models.Q(
            fine_amount_clp__gte=1, fine_amount_clp__lte=99999999,
            refund_amount_clp__gte=1, refund_amount_clp__lte=99999999,
            refund_amount_minor__gte=1, refund_amount_minor__lte=999999999999),
            name="paypal_breach_obligation_amounts_valid")]}),
        migrations.RunPython(install, uninstall),
    ]
