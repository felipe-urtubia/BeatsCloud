import uuid
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

FORWARD = "CREATE FUNCTION beatscloud_paypal_refund_reservation_guard()\nRETURNS trigger LANGUAGE plpgsql AS $guard$\nBEGIN\n    IF TG_OP = 'DELETE' THEN\n        RAISE EXCEPTION 'Refund reservation cannot be deleted' USING ERRCODE='23514';\n    END IF;\n    IF TG_OP = 'UPDATE' THEN\n        IF NEW IS DISTINCT FROM OLD THEN\n            RAISE EXCEPTION 'Refund reservation is immutable' USING ERRCODE='23514';\n        END IF;\n        RETURN NEW;\n    END IF;\n    IF NOT EXISTS (\n        SELECT 1 FROM app_paypalsubscriptionbreachobligation b\n        JOIN app_subscriptionreport r ON r.id=b.report_id\n        JOIN app_subscriptionbreachdecision d ON d.report_id=r.id\n        JOIN app_paymentorder o ON o.id=b.order_id\n        JOIN app_paymentattempt a ON a.id=o.commercial_fulfilled_attempt_id AND a.order_id=o.id\n        JOIN app_subscriptionpaymentcontract c ON c.order_id=o.id AND c.attempt_id=a.id\n        JOIN app_usuario u ON u.__USER_PK__=r.artist_id AND u.user_id=o.buyer_id\n        JOIN app_usuario p ON p.__USER_PK__=r.producer_id\n        JOIN auth_user actor ON actor.id=NEW.reserved_by_id\n        WHERE b.id=NEW.obligation_id AND a.id=NEW.capture_id\n          AND r.payment_order_id=o.id AND r.payment_id IS NULL\n          AND r.status='RESOLVED' AND d.decided_by_id=r.reviewed_by_id\n          AND r.reviewed_at IS NOT NULL AND r.reviewed_at <= NEW.created_at\n          AND length(btrim(r.resolution)) BETWEEN 20 AND 2000\n          AND length(btrim(d.defense_review_note)) BETWEEN 20 AND 2000\n          AND actor.is_active AND actor.is_staff AND actor.is_superuser\n          AND actor.id NOT IN (u.user_id,p.user_id)\n          AND o.kind='SUBSCRIPTION' AND o.status='FULFILLED' AND o.subscription_id=r.subscription_id\n          AND a.provider='PAYPAL' AND a.environment='LIVE' AND a.status='CAPTURED' AND a.currency='USD'\n          AND a.capture_reference IS NOT NULL AND a.capture_verified_at IS NOT NULL\n          AND a.exchange_rate_clp_per_usd BETWEEN 1 AND 100000\n          AND NEW.amount_minor=b.refund_amount_minor AND NEW.amount_minor=a.amount_minor\n          AND b.refund_amount_clp=o.amount_clp\n          AND a.capture_verified_at <= o.commercial_fulfilled_at\n          AND o.commercial_fulfilled_at <= b.created_at\n          AND b.created_at <= NEW.created_at AND NEW.created_at <= clock_timestamp()\n          AND NEW.request_id <> '00000000-0000-0000-0000-000000000000'::uuid\n    ) THEN\n        RAISE EXCEPTION 'Invalid refund reservation evidence' USING ERRCODE='23514';\n    END IF;\n    RETURN NEW;\nEND;\n$guard$;\nCREATE TRIGGER beatscloud_paypal_refund_reservation_trigger\nBEFORE INSERT OR UPDATE OR DELETE ON app_paypalsubscriptionrefundattempt\nFOR EACH ROW EXECUTE FUNCTION beatscloud_paypal_refund_reservation_guard();\n"
REVERSE = 'DROP TRIGGER beatscloud_paypal_refund_reservation_trigger ON app_paypalsubscriptionrefundattempt; DROP FUNCTION beatscloud_paypal_refund_reservation_guard();'


def install(apps, schema_editor):
    user_pk = schema_editor.quote_name(apps.get_model("app", "Usuario")._meta.pk.column)
    schema_editor.execute(FORWARD.replace("__USER_PK__", user_pk))


def uninstall(apps, schema_editor):
    if apps.get_model("app", "PayPalSubscriptionRefundAttempt").objects.using(schema_editor.connection.alias).exists():
        raise RuntimeError("Refund reservations exist; archival migration required.")
    schema_editor.execute(REVERSE)


class Migration(migrations.Migration):
    dependencies = [("app", "0063_paypal_subscription_breach_obligation"), migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(name="PayPalSubscriptionRefundAttempt", fields=[
            ("id", models.BigAutoField(primary_key=True, serialize=False)),
            ("obligation", models.OneToOneField(to="app.paypalsubscriptionbreachobligation", on_delete=django.db.models.deletion.PROTECT, related_name="refund_attempt", editable=False)),
            ("capture", models.OneToOneField(to="app.paymentattempt", on_delete=django.db.models.deletion.PROTECT, related_name="subscription_refund_attempt", editable=False)),
            ("request_id", models.UUIDField(default=uuid.uuid4, unique=True, editable=False)),
            ("reserved_by", models.ForeignKey(to=settings.AUTH_USER_MODEL, on_delete=django.db.models.deletion.PROTECT, related_name="reserved_paypal_subscription_refunds", editable=False)),
            ("amount_minor", models.PositiveBigIntegerField(editable=False)),
            ("created_at", models.DateTimeField(auto_now_add=True)),
        ], options={"constraints": [models.CheckConstraint(
            condition=models.Q(amount_minor__gte=1, amount_minor__lte=999999999999),
            name="paypal_subscription_refund_amount_valid")]}),
        migrations.RunPython(install, uninstall),
    ]
