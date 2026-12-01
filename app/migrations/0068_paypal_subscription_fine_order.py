import django.db.models.deletion
from django.db import migrations, models
FORWARD = "CREATE FUNCTION beatscloud_paypal_fine_order_guard()\nRETURNS trigger LANGUAGE plpgsql AS $guard$\nBEGIN\n    IF TG_OP = 'DELETE' THEN\n        RAISE EXCEPTION 'Fine order cannot be deleted' USING ERRCODE='23514';\n    END IF;\n    IF TG_OP = 'UPDATE' THEN\n        IF NEW IS NOT DISTINCT FROM OLD THEN RETURN NEW; END IF;\n        IF NEW.id <> OLD.id OR NEW.intent_id <> OLD.intent_id OR NEW.created_at <> OLD.created_at\n           OR OLD.status <> 'STARTING' OR NEW.status NOT IN ('PENDING','REVIEW_REQUIRED')\n           OR NEW.updated_at < OLD.updated_at OR NEW.updated_at > clock_timestamp() THEN\n            RAISE EXCEPTION 'Invalid fine order transition' USING ERRCODE='23514';\n        END IF;\n        RETURN NEW;\n    END IF;\n    IF NEW.status <> 'STARTING' OR NEW.provider_reference IS NOT NULL OR NOT EXISTS (\n        SELECT 1 FROM app_paypalsubscriptionfinepaymentintent i\n        JOIN app_paypalsubscriptionfinereservation f ON f.id=i.reservation_id\n        JOIN app_paypalsubscriptionbreachobligation b ON b.id=f.obligation_id\n        JOIN app_subscriptionreport r ON r.id=b.report_id\n        JOIN app_usuario p ON p.__USER_PK__=r.producer_id\n        JOIN auth_user u ON u.id=f.payer_id AND u.id=p.user_id\n        JOIN app_paymentorder o ON o.__ORDER_PK__=b.order_id\n        JOIN app_paymentattempt a ON a.__ATTEMPT_PK__=o.commercial_fulfilled_attempt_id AND a.order_id=o.__ORDER_PK__\n        WHERE i.id=NEW.intent_id AND u.is_active AND p.cuenta_cerrada_en IS NULL\n          AND r.status='RESOLVED' AND o.status='FULFILLED' AND o.kind='SUBSCRIPTION'\n          AND a.provider='PAYPAL' AND a.environment='LIVE' AND a.status='CAPTURED'\n          AND i.accepted_at <= NEW.created_at AND NEW.created_at <= NEW.updated_at\n          AND NEW.updated_at <= clock_timestamp()\n    ) THEN\n        RAISE EXCEPTION 'Invalid fine order claim' USING ERRCODE='23514';\n    END IF;\n    RETURN NEW;\nEND;\n$guard$;\nCREATE TRIGGER beatscloud_paypal_fine_order_trigger BEFORE INSERT OR UPDATE OR DELETE\nON app_paypalsubscriptionfineorder FOR EACH ROW EXECUTE FUNCTION beatscloud_paypal_fine_order_guard();\n"
REVERSE = "DROP TRIGGER beatscloud_paypal_fine_order_trigger ON app_paypalsubscriptionfineorder; DROP FUNCTION beatscloud_paypal_fine_order_guard();"


def install(apps, schema_editor):
    sql = FORWARD
    for token, model in (("__USER_PK__", "Usuario"), ("__ORDER_PK__", "PaymentOrder"), ("__ATTEMPT_PK__", "PaymentAttempt")):
        sql = sql.replace(token, schema_editor.quote_name(apps.get_model("app", model)._meta.pk.column))
    schema_editor.execute(sql)


def uninstall(apps, schema_editor):
    if apps.get_model("app", "PayPalSubscriptionFineOrder").objects.using(schema_editor.connection.alias).exists():
        raise RuntimeError("Fine order history exists; archival migration required.")
    schema_editor.execute(REVERSE)


class Migration(migrations.Migration):
    dependencies = [("app", "0067_paypal_subscription_fine_payment_intent")]
    operations = [migrations.CreateModel(name="PayPalSubscriptionFineOrder", fields=[
        ("id", models.BigAutoField(primary_key=True, serialize=False)),
        ("intent", models.OneToOneField(to="app.paypalsubscriptionfinepaymentintent", on_delete=django.db.models.deletion.PROTECT, related_name="provider_order", editable=False)),
        ("status", models.CharField(max_length=20, default="STARTING", editable=False)),
        ("provider_reference", models.CharField(max_length=64, unique=True, null=True, blank=True, editable=False)),
        ("created_at", models.DateTimeField(auto_now_add=True)),
        ("updated_at", models.DateTimeField(auto_now=True)),
    ], options={"constraints": [models.CheckConstraint(
        condition=(models.Q(status__in=["STARTING", "REVIEW_REQUIRED"], provider_reference__isnull=True)
                   | models.Q(status="PENDING", provider_reference__regex=r"^[A-Za-z0-9_-]{1,64}$", provider_reference__isnull=False)),
        name="paypal_fine_order_state_valid")]}), migrations.RunPython(install, uninstall)]
