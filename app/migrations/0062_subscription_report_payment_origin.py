import django.db.models.deletion
from django.db import migrations, models


FORWARD = """
CREATE FUNCTION beatscloud_paypal_report_guard()
RETURNS trigger LANGUAGE plpgsql AS $guard$
BEGIN
    IF TG_OP = 'DELETE' THEN
        IF OLD.payment_order_id IS NOT NULL THEN
            RAISE EXCEPTION 'PayPal report history cannot be deleted' USING ERRCODE='23514';
        END IF;
        RETURN OLD;
    END IF;
    IF TG_OP = 'UPDATE' THEN
        IF OLD.payment_order_id IS NOT NULL OR NEW.payment_order_id IS NOT NULL THEN
            IF ROW(NEW.id, NEW.payment_id, NEW.payment_order_id, NEW.artist_id,
                   NEW.producer_id, NEW.subscription_id, NEW.created_at, NEW.reason, NEW.description)
               IS DISTINCT FROM
               ROW(OLD.id, OLD.payment_id, OLD.payment_order_id, OLD.artist_id,
                   OLD.producer_id, OLD.subscription_id, OLD.created_at, OLD.reason, OLD.description) THEN
                RAISE EXCEPTION 'PayPal report identity is immutable' USING ERRCODE='23514';
            END IF;
        END IF;
        RETURN NEW;
    END IF;
    IF NEW.payment_order_id IS NULL THEN
        RETURN NEW;
    END IF;
    IF NEW.payment_id IS NOT NULL OR NOT EXISTS (
        SELECT 1 FROM app_paymentorder o
        JOIN app_paymentattempt a ON a.id=o.commercial_fulfilled_attempt_id AND a.order_id=o.id
        JOIN app_subscriptionpaymentcontract c ON c.order_id=o.id AND c.attempt_id=a.id
        JOIN app_usuario u ON u.__USER_PK__=NEW.artist_id AND u.user_id=o.buyer_id
        JOIN app_suscripcion s ON s.__PLAN_PK__=o.subscription_id AND s.user_id=NEW.producer_id
        WHERE o.id=NEW.payment_order_id AND o.subscription_id=NEW.subscription_id
          AND o.kind='SUBSCRIPTION' AND o.status='FULFILLED' AND o.currency='CLP'
          AND a.provider='PAYPAL' AND a.environment='LIVE' AND a.currency='USD' AND a.status='CAPTURED'
          AND a.exchange_rate_clp_per_usd BETWEEN 1 AND 100000
          AND a.capture_verified_at >= o.created_at AND a.capture_verified_at <= o.commercial_fulfilled_at
          AND c.prepared_at >= a.capture_verified_at AND c.prepared_at <= o.commercial_fulfilled_at
          AND o.commercial_fulfilled_at <= NEW.created_at AND NEW.created_at <= clock_timestamp()
    ) THEN
        RAISE EXCEPTION 'Invalid PayPal report contract' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END;
$guard$;
CREATE TRIGGER beatscloud_paypal_report_guard_trigger
BEFORE INSERT OR UPDATE OR DELETE ON app_subscriptionreport
FOR EACH ROW EXECUTE FUNCTION beatscloud_paypal_report_guard();

CREATE FUNCTION beatscloud_webpay_resolution_origin_guard()
RETURNS trigger LANGUAGE plpgsql AS $guard$
BEGIN
    IF EXISTS (SELECT 1 FROM app_subscriptionreport r
               WHERE r.id=NEW.report_id AND r.payment_order_id IS NOT NULL) THEN
        RAISE EXCEPTION 'PayPal report cannot use Webpay resolution' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END;
$guard$;
CREATE TRIGGER beatscloud_webpay_resolution_origin_guard_trigger
BEFORE INSERT OR UPDATE OF report_id ON app_subscriptionbreachresolution
FOR EACH ROW EXECUTE FUNCTION beatscloud_webpay_resolution_origin_guard();
"""

REVERSE = """
DROP TRIGGER beatscloud_webpay_resolution_origin_guard_trigger ON app_subscriptionbreachresolution;
DROP FUNCTION beatscloud_webpay_resolution_origin_guard();
DROP TRIGGER beatscloud_paypal_report_guard_trigger ON app_subscriptionreport;
DROP FUNCTION beatscloud_paypal_report_guard();
"""


def install(apps, schema_editor):
    user_pk = schema_editor.quote_name(apps.get_model("app", "Usuario")._meta.pk.column)
    plan_pk = schema_editor.quote_name(apps.get_model("app", "Suscripcion")._meta.pk.column)
    schema_editor.execute(FORWARD.replace("__USER_PK__", user_pk).replace("__PLAN_PK__", plan_pk))


def uninstall(apps, schema_editor):
    # No automatic conversion to a fictitious Webpay transaction on rollback.
    if apps.get_model("app", "SubscriptionReport").objects.using(schema_editor.connection.alias).filter(payment_order__isnull=False).exists():
        raise RuntimeError("PayPal reports exist; explicit archival migration required.")
    schema_editor.execute(REVERSE)


class Migration(migrations.Migration):
    dependencies = [("app", "0061_subscription_commercial_fulfillment")]
    operations = [
        migrations.AlterField(
            model_name="subscriptionreport", name="payment",
            field=models.ForeignKey(to="app.webpaytransaction", on_delete=django.db.models.deletion.PROTECT,
                related_name="subscription_reports", null=True, blank=True),
        ),
        migrations.AddField(
            model_name="subscriptionreport", name="payment_order",
            field=models.ForeignKey(to="app.paymentorder", on_delete=django.db.models.deletion.PROTECT,
                related_name="subscription_reports", null=True, blank=True, editable=False),
        ),
        migrations.AddConstraint(
            model_name="subscriptionreport",
            constraint=models.CheckConstraint(condition=(
                models.Q(payment__isnull=False, payment_order__isnull=True)
                | models.Q(payment__isnull=True, payment_order__isnull=False)
            ), name="subscription_report_one_payment_origin"),
        ),
        migrations.RunPython(install, uninstall),
    ]
