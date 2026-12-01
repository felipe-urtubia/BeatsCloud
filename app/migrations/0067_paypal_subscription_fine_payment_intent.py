import django.db.models.deletion
from django.db import migrations, models

FORWARD = "CREATE FUNCTION beatscloud_paypal_fine_intent_guard()\nRETURNS trigger LANGUAGE plpgsql AS $guard$\nBEGIN\n    IF TG_OP = 'DELETE' THEN\n        RAISE EXCEPTION 'Fine payment intent cannot be deleted' USING ERRCODE='23514';\n    END IF;\n    IF TG_OP = 'UPDATE' THEN\n        IF NEW IS DISTINCT FROM OLD THEN\n            RAISE EXCEPTION 'Fine payment terms are immutable' USING ERRCODE='23514';\n        END IF;\n        RETURN NEW;\n    END IF;\n    IF NOT EXISTS (\n        SELECT 1 FROM app_paypalsubscriptionfinereservation f\n        JOIN app_paypalsubscriptionbreachobligation b ON b.id=f.obligation_id\n        JOIN app_subscriptionreport r ON r.id=b.report_id\n        JOIN app_usuario p ON p.__USER_PK__=r.producer_id\n        JOIN auth_user actor ON actor.id=f.payer_id AND actor.id=p.user_id\n        WHERE f.id=NEW.reservation_id AND actor.is_active\n          AND p.cuenta_cerrada_en IS NULL AND r.status='RESOLVED'\n          AND f.amount_clp=b.fine_amount_clp AND f.amount_clp=NEW.amount_clp\n          AND NEW.currency='USD' AND NEW.rate_clp_per_usd BETWEEN 1 AND 100000\n          AND NEW.amount_minor BETWEEN 1 AND 999999999999\n          AND f.amount_clp::numeric * 200 >= (NEW.amount_minor::numeric * 2 - 1) * NEW.rate_clp_per_usd\n          AND f.amount_clp::numeric * 200 < (NEW.amount_minor::numeric * 2 + 1) * NEW.rate_clp_per_usd\n          AND f.created_at <= NEW.accepted_at AND NEW.accepted_at <= clock_timestamp()\n    ) THEN\n        RAISE EXCEPTION 'Invalid fine payment terms' USING ERRCODE='23514';\n    END IF;\n    RETURN NEW;\nEND;\n$guard$;\nCREATE TRIGGER beatscloud_paypal_fine_intent_trigger\nBEFORE INSERT OR UPDATE OR DELETE ON app_paypalsubscriptionfinepaymentintent\nFOR EACH ROW EXECUTE FUNCTION beatscloud_paypal_fine_intent_guard();\n"
REVERSE = "DROP TRIGGER beatscloud_paypal_fine_intent_trigger ON app_paypalsubscriptionfinepaymentintent; DROP FUNCTION beatscloud_paypal_fine_intent_guard();"


def install(apps, schema_editor):
    user_pk = schema_editor.quote_name(apps.get_model("app", "Usuario")._meta.pk.column)
    schema_editor.execute(FORWARD.replace("__USER_PK__", user_pk))


def uninstall(apps, schema_editor):
    if apps.get_model("app", "PayPalSubscriptionFinePaymentIntent").objects.using(schema_editor.connection.alias).exists():
        raise RuntimeError("Accepted fine payment terms exist; archival migration required.")
    schema_editor.execute(REVERSE)


class Migration(migrations.Migration):
    dependencies = [("app", "0066_paypal_subscription_fine_reservation")]
    operations = [
        migrations.CreateModel(name="PayPalSubscriptionFinePaymentIntent", fields=[
            ("id", models.BigAutoField(primary_key=True, serialize=False)),
            ("reservation", models.OneToOneField(to="app.paypalsubscriptionfinereservation", on_delete=django.db.models.deletion.PROTECT, related_name="payment_intent", editable=False)),
            ("amount_clp", models.PositiveBigIntegerField(editable=False)),
            ("amount_minor", models.PositiveBigIntegerField(editable=False)),
            ("currency", models.CharField(max_length=3, default="USD", editable=False)),
            ("rate_clp_per_usd", models.DecimalField(max_digits=12, decimal_places=6, editable=False)),
            ("accepted_at", models.DateTimeField(auto_now_add=True)),
        ], options={"constraints": [
            models.CheckConstraint(condition=models.Q(amount_clp__gte=1, amount_clp__lte=99999999), name="paypal_fine_intent_clp_valid"),
            models.CheckConstraint(condition=models.Q(amount_minor__gte=1, amount_minor__lte=999999999999), name="paypal_fine_intent_usd_valid"),
            models.CheckConstraint(condition=models.Q(currency="USD", rate_clp_per_usd__gte=1, rate_clp_per_usd__lte=100000), name="paypal_fine_intent_currency_rate"),
        ]}),
        migrations.RunPython(install, uninstall),
    ]
