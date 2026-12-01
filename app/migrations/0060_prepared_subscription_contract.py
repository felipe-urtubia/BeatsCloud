from django.db import migrations, models
import django.db.models.deletion

FORWARD = """
CREATE FUNCTION beatscloud_subscription_contract_guard()
RETURNS trigger LANGUAGE plpgsql AS $guard$
DECLARE
    original app_paymentorder%ROWTYPE;
    evidence app_paymentattempt%ROWTYPE;
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'Prepared subscription contract cannot be deleted'
            USING ERRCODE = '23514';
    END IF;
    IF TG_OP = 'UPDATE' THEN
        IF NEW IS DISTINCT FROM OLD THEN
            RAISE EXCEPTION 'Prepared subscription contract is immutable'
                USING ERRCODE = '23514';
        END IF;
        RETURN NEW;
    END IF;

    SELECT * INTO original FROM app_paymentorder
    WHERE id = NEW.order_id FOR UPDATE;
    IF NOT FOUND OR original.kind <> 'SUBSCRIPTION'
        OR original.status <> 'REVIEW_REQUIRED'
        OR original.subscription_id IS NULL
        OR original.currency <> 'CLP'
        OR jsonb_typeof(original.subscription_snapshot) IS DISTINCT FROM 'object'
        OR original.subscription_snapshot->'precio' IS DISTINCT FROM to_jsonb(original.amount_clp)
    THEN
        RAISE EXCEPTION 'Original subscription order required'
            USING ERRCODE = '23514';
    END IF;

    SELECT * INTO evidence FROM app_paymentattempt
    WHERE id = NEW.attempt_id FOR UPDATE;
    IF NOT FOUND OR evidence.order_id IS DISTINCT FROM original.id
        OR evidence.provider <> 'PAYPAL'
        OR evidence.environment <> 'LIVE'
        OR evidence.currency <> 'USD'
        OR evidence.status <> 'CAPTURED'
        OR evidence.provider_reference IS NULL
        OR evidence.provider_reference !~ '^[A-Za-z0-9_-]{1,64}$'
        OR evidence.capture_reference IS NULL
        OR evidence.capture_reference !~ '^[A-Za-z0-9_-]{1,64}$'
        OR evidence.capture_verified_at IS NULL
        OR evidence.capture_verified_at < original.created_at
        OR NEW.prepared_at IS NULL
        OR NEW.prepared_at < evidence.capture_verified_at
        OR NEW.prepared_at > clock_timestamp()
        OR evidence.exchange_rate_clp_per_usd IS NULL
        OR NOT (evidence.exchange_rate_clp_per_usd BETWEEN 1 AND 100000)
        OR original.amount_clp::numeric * 200 <
           (evidence.amount_minor::numeric * 2 - 1) * evidence.exchange_rate_clp_per_usd
        OR original.amount_clp::numeric * 200 >=
           (evidence.amount_minor::numeric * 2 + 1) * evidence.exchange_rate_clp_per_usd
    THEN
        RAISE EXCEPTION 'Verified commercial subscription capture required'
            USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$guard$;

CREATE TRIGGER beatscloud_subscription_contract_guard_trigger
BEFORE INSERT OR UPDATE OR DELETE ON app_subscriptionpaymentcontract
FOR EACH ROW EXECUTE FUNCTION beatscloud_subscription_contract_guard();
"""

REVERSE = """
DROP TRIGGER beatscloud_subscription_contract_guard_trigger
ON app_subscriptionpaymentcontract;
DROP FUNCTION beatscloud_subscription_contract_guard();
"""


class Migration(migrations.Migration):
    dependencies = [("app", "0059_paypal_exchange_rate")]
    operations = [
        migrations.CreateModel(
            name="SubscriptionPaymentContract",
            fields=[
                ("id", models.BigAutoField(primary_key=True, serialize=False)),
                ("order", models.OneToOneField(to="app.paymentorder", on_delete=django.db.models.deletion.PROTECT, related_name="prepared_subscription_contract", editable=False)),
                ("attempt", models.OneToOneField(to="app.paymentattempt", on_delete=django.db.models.deletion.PROTECT, related_name="prepared_subscription_contract", editable=False)),
                ("prepared_at", models.DateTimeField(editable=False)),
            ],
        ),
        migrations.RunSQL(FORWARD, REVERSE),
    ]
