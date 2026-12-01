import django.db.models.deletion
from django.db import migrations, models
FORWARD = "CREATE FUNCTION beatscloud_paypal_fine_capture_guard()\nRETURNS trigger LANGUAGE plpgsql AS $guard$\nBEGIN\n    IF TG_OP = 'DELETE' THEN\n        RAISE EXCEPTION 'Fine capture cannot be deleted' USING ERRCODE='23514';\n    END IF;\n    IF TG_OP = 'UPDATE' THEN\n        IF NEW IS NOT DISTINCT FROM OLD THEN RETURN NEW; END IF;\n        IF NEW.id <> OLD.id OR NEW.order_id <> OLD.order_id OR NEW.created_at <> OLD.created_at\n           OR OLD.status NOT IN ('PROCESSING','REVIEW_REQUIRED')\n           OR NEW.status NOT IN ('REVIEW_REQUIRED','CONFIRMED')\n           OR NEW.updated_at < OLD.updated_at OR NEW.updated_at > clock_timestamp()\n           OR (NEW.status = 'CONFIRMED' AND (NEW.verified_at < NEW.created_at OR NEW.verified_at > NEW.updated_at)) THEN\n            RAISE EXCEPTION 'Invalid fine capture transition' USING ERRCODE='23514';\n        END IF;\n        RETURN NEW;\n    END IF;\n    IF NEW.status <> 'PROCESSING' OR NEW.capture_reference IS NOT NULL OR NEW.verified_at IS NOT NULL OR NOT EXISTS (\n        SELECT 1 FROM app_paypalsubscriptionfineorder f\n        WHERE f.id=NEW.order_id AND f.status='PENDING' AND f.provider_reference IS NOT NULL\n          AND f.updated_at <= NEW.created_at AND NEW.created_at <= NEW.updated_at\n          AND NEW.updated_at <= clock_timestamp()\n    ) THEN\n        RAISE EXCEPTION 'Invalid fine capture claim' USING ERRCODE='23514';\n    END IF;\n    RETURN NEW;\nEND;\n$guard$;\nCREATE TRIGGER beatscloud_paypal_fine_capture_trigger BEFORE INSERT OR UPDATE OR DELETE\nON app_paypalsubscriptionfinecapture FOR EACH ROW EXECUTE FUNCTION beatscloud_paypal_fine_capture_guard();\n"
REVERSE = "DROP TRIGGER beatscloud_paypal_fine_capture_trigger ON app_paypalsubscriptionfinecapture; DROP FUNCTION beatscloud_paypal_fine_capture_guard();"


def uninstall(apps, schema_editor):
    if apps.get_model("app", "PayPalSubscriptionFineCapture").objects.using(schema_editor.connection.alias).exists():
        raise RuntimeError("Fine capture history exists; archival migration required.")
    schema_editor.execute(REVERSE)


class Migration(migrations.Migration):
    dependencies = [("app", "0068_paypal_subscription_fine_order")]
    operations = [migrations.CreateModel(name="PayPalSubscriptionFineCapture", fields=[
        ("id", models.BigAutoField(primary_key=True, serialize=False)),
        ("order", models.OneToOneField(to="app.paypalsubscriptionfineorder", on_delete=django.db.models.deletion.PROTECT, related_name="capture_execution", editable=False)),
        ("status", models.CharField(max_length=20, default="PROCESSING", editable=False)),
        ("capture_reference", models.CharField(max_length=64, unique=True, null=True, blank=True, editable=False)),
        ("verified_at", models.DateTimeField(null=True, blank=True, editable=False)),
        ("created_at", models.DateTimeField(auto_now_add=True)),
        ("updated_at", models.DateTimeField(auto_now=True)),
    ], options={"constraints": [models.CheckConstraint(
        condition=(models.Q(status__in=["PROCESSING", "REVIEW_REQUIRED"], capture_reference__isnull=True, verified_at__isnull=True)
                   | models.Q(status="CONFIRMED", capture_reference__isnull=False, capture_reference__regex=r"^[A-Za-z0-9_-]{1,64}$", verified_at__isnull=False)),
        name="paypal_fine_capture_state_valid")]}), migrations.RunSQL(FORWARD, reverse_sql=migrations.RunSQL.noop),
        migrations.RunPython(migrations.RunPython.noop, uninstall)]
