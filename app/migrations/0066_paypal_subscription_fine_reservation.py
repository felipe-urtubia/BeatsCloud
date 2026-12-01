import uuid
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

FORWARD = "CREATE FUNCTION beatscloud_paypal_fine_reservation_guard()\nRETURNS trigger LANGUAGE plpgsql AS $guard$\nBEGIN\n    IF TG_OP = 'DELETE' THEN\n        RAISE EXCEPTION 'Fine reservation cannot be deleted' USING ERRCODE='23514';\n    END IF;\n    IF TG_OP = 'UPDATE' THEN\n        IF NEW IS DISTINCT FROM OLD THEN\n            RAISE EXCEPTION 'Fine reservation is immutable' USING ERRCODE='23514';\n        END IF;\n        RETURN NEW;\n    END IF;\n    IF NOT EXISTS (\n        SELECT 1 FROM app_paypalsubscriptionbreachobligation b\n        JOIN app_subscriptionreport r ON r.id=b.report_id\n        JOIN app_paymentorder o ON o.id=b.order_id\n        JOIN app_paymentattempt a ON a.id=o.commercial_fulfilled_attempt_id AND a.order_id=o.id\n        JOIN app_subscriptionpaymentcontract c ON c.order_id=o.id AND c.attempt_id=a.id\n        JOIN app_usuario p ON p.__USER_PK__=r.producer_id\n        JOIN auth_user actor ON actor.id=p.user_id\n        WHERE b.id=NEW.obligation_id AND actor.id=NEW.payer_id\n          AND actor.is_active AND p.cuenta_cerrada_en IS NULL\n          AND r.payment_order_id=o.id AND r.payment_id IS NULL AND r.status='RESOLVED'\n          AND o.kind='SUBSCRIPTION' AND o.status='FULFILLED'\n          AND a.provider='PAYPAL' AND a.environment='LIVE' AND a.status='CAPTURED'\n          AND o.buyer_id <> NEW.payer_id AND o.subscription_id=r.subscription_id\n          AND b.fine_amount_clp=NEW.amount_clp\n          AND b.created_at <= NEW.created_at AND NEW.created_at <= clock_timestamp()\n          AND NEW.request_id <> '00000000-0000-0000-0000-000000000000'::uuid\n    ) THEN\n        RAISE EXCEPTION 'Invalid fine reservation evidence' USING ERRCODE='23514';\n    END IF;\n    RETURN NEW;\nEND;\n$guard$;\nCREATE TRIGGER beatscloud_paypal_fine_reservation_trigger\nBEFORE INSERT OR UPDATE OR DELETE ON app_paypalsubscriptionfinereservation\nFOR EACH ROW EXECUTE FUNCTION beatscloud_paypal_fine_reservation_guard();\n"
REVERSE = "DROP TRIGGER beatscloud_paypal_fine_reservation_trigger ON app_paypalsubscriptionfinereservation; DROP FUNCTION beatscloud_paypal_fine_reservation_guard();"


def install(apps, schema_editor):
    user_pk = schema_editor.quote_name(apps.get_model("app", "Usuario")._meta.pk.column)
    schema_editor.execute(FORWARD.replace("__USER_PK__", user_pk))


def uninstall(apps, schema_editor):
    if apps.get_model("app", "PayPalSubscriptionFineReservation").objects.using(schema_editor.connection.alias).exists():
        raise RuntimeError("Fine reservations exist; archival migration required.")
    schema_editor.execute(REVERSE)


class Migration(migrations.Migration):
    dependencies = [("app", "0065_paypal_subscription_refund_execution"), migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(name="PayPalSubscriptionFineReservation", fields=[
            ("id", models.BigAutoField(primary_key=True, serialize=False)),
            ("obligation", models.OneToOneField(to="app.paypalsubscriptionbreachobligation", on_delete=django.db.models.deletion.PROTECT, related_name="fine_reservation", editable=False)),
            ("payer", models.ForeignKey(to=settings.AUTH_USER_MODEL, on_delete=django.db.models.deletion.PROTECT, related_name="paypal_subscription_fine_reservations", editable=False)),
            ("request_id", models.UUIDField(default=uuid.uuid4, unique=True, editable=False)),
            ("amount_clp", models.PositiveBigIntegerField(editable=False)),
            ("created_at", models.DateTimeField(auto_now_add=True)),
        ], options={"constraints": [models.CheckConstraint(condition=models.Q(amount_clp__gte=1, amount_clp__lte=99999999), name="paypal_fine_reservation_amount_valid")]}),
        migrations.RunPython(install, uninstall),
    ]
