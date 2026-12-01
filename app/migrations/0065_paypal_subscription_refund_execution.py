import django.db.models.deletion
from django.db import migrations, models

FORWARD = "CREATE FUNCTION beatscloud_paypal_refund_execution_guard()\nRETURNS trigger LANGUAGE plpgsql AS $guard$\nBEGIN\n    IF TG_OP = 'DELETE' THEN\n        RAISE EXCEPTION 'Refund execution cannot be deleted' USING ERRCODE='23514';\n    END IF;\n    IF TG_OP = 'INSERT' THEN\n        IF NEW.status <> 'PROCESSING' OR NEW.refund_reference IS NOT NULL OR NEW.confirmed_at IS NOT NULL\n           OR NOT EXISTS (SELECT 1 FROM app_paypalsubscriptionrefundattempt r\n               WHERE r.id=NEW.reservation_id AND r.created_at <= NEW.created_at)\n        THEN RAISE EXCEPTION 'Invalid initial execution' USING ERRCODE='23514'; END IF;\n    ELSE\n        IF NEW.id <> OLD.id OR NEW.reservation_id <> OLD.reservation_id OR NEW.created_at <> OLD.created_at\n           OR (OLD.refund_reference IS NOT NULL AND NEW.refund_reference IS DISTINCT FROM OLD.refund_reference)\n           OR (OLD.status='CONFIRMED' AND NEW IS DISTINCT FROM OLD)\n           OR (OLD.status='REVIEW_REQUIRED' AND NEW.status='PROCESSING')\n        THEN RAISE EXCEPTION 'Invalid refund execution transition' USING ERRCODE='23514'; END IF;\n        IF NEW.status='CONFIRMED' AND OLD.refund_reference IS NULL\n        THEN RAISE EXCEPTION 'Refund reference must be recorded before confirmation' USING ERRCODE='23514'; END IF;\n    END IF;\n    IF (NEW.refund_reference IS NOT NULL AND NEW.refund_reference !~ '^[A-Za-z0-9_-]{1,64}$')\n       OR NEW.updated_at < NEW.created_at OR NEW.updated_at > clock_timestamp()\n       OR (NEW.confirmed_at IS NOT NULL AND NOT (NEW.confirmed_at BETWEEN NEW.created_at AND NEW.updated_at))\n    THEN RAISE EXCEPTION 'Invalid refund evidence' USING ERRCODE='23514'; END IF;\n    RETURN NEW;\nEND;\n$guard$;\nCREATE TRIGGER beatscloud_paypal_refund_execution_trigger\nBEFORE INSERT OR UPDATE OR DELETE ON app_paypalsubscriptionrefundexecution\nFOR EACH ROW EXECUTE FUNCTION beatscloud_paypal_refund_execution_guard();\n"
REVERSE = "DROP TRIGGER beatscloud_paypal_refund_execution_trigger ON app_paypalsubscriptionrefundexecution; DROP FUNCTION beatscloud_paypal_refund_execution_guard();"


def uninstall(apps, schema_editor):
    if apps.get_model("app", "PayPalSubscriptionRefundExecution").objects.using(schema_editor.connection.alias).exists():
        raise RuntimeError("Refund executions exist; archival migration required.")
    schema_editor.execute(REVERSE)


def install(apps, schema_editor):
    schema_editor.execute(FORWARD)


class Migration(migrations.Migration):
    dependencies = [("app", "0064_paypal_subscription_refund_reservation")]
    operations = [
        migrations.CreateModel(name="PayPalSubscriptionRefundExecution", fields=[
            ("id", models.BigAutoField(primary_key=True, serialize=False)),
            ("reservation", models.OneToOneField(to="app.paypalsubscriptionrefundattempt", on_delete=django.db.models.deletion.PROTECT, related_name="execution", editable=False)),
            ("status", models.CharField(max_length=20, default="PROCESSING", editable=False)),
            ("refund_reference", models.CharField(max_length=64, null=True, blank=True, unique=True, editable=False)),
            ("confirmed_at", models.DateTimeField(null=True, blank=True, editable=False)),
            ("created_at", models.DateTimeField(auto_now_add=True)),
            ("updated_at", models.DateTimeField(auto_now=True)),
        ], options={"constraints": [models.CheckConstraint(
            condition=(models.Q(status__in=["PROCESSING", "REVIEW_REQUIRED"], confirmed_at__isnull=True)
                       | models.Q(status="CONFIRMED", confirmed_at__isnull=False, refund_reference__isnull=False)),
            name="paypal_refund_execution_state_valid")]}),
        migrations.RunPython(install, uninstall),
    ]
