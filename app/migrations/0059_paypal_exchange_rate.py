from django.db import migrations, models


FORWARD = """
CREATE FUNCTION beatscloud_payment_exchange_rate_guard()
RETURNS trigger LANGUAGE plpgsql AS $guard$
DECLARE
    amount_clp numeric;
    rate numeric;
BEGIN

    IF TG_OP = 'UPDATE' THEN
        IF NEW.exchange_rate_clp_per_usd
            IS DISTINCT FROM OLD.exchange_rate_clp_per_usd
        THEN
            RAISE EXCEPTION 'Original exchange rate is immutable'
                USING ERRCODE = '23514';
        END IF;

        RETURN NEW;
    END IF;

    rate := NEW.exchange_rate_clp_per_usd;

    -- Preserve historical attempts without invented rates.
    IF rate IS NULL THEN
        RETURN NEW;
    END IF;

    IF NEW.provider <> 'PAYPAL'
        OR NEW.currency <> 'USD'
        OR NOT (rate BETWEEN 1 AND 100000)
    THEN
        RAISE EXCEPTION 'Invalid payment exchange rate'
            USING ERRCODE = '23514';
    END IF;

    SELECT o.amount_clp
    INTO amount_clp
    FROM app_paymentorder o
    WHERE o.id = NEW.order_id;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Original payment order missing'
            USING ERRCODE = '23514';
    END IF;

    -- Exact HALF_UP comparison without floating point division.
    IF amount_clp * 200
            < (NEW.amount_minor::numeric * 2 - 1) * rate
        OR amount_clp * 200
            >= (NEW.amount_minor::numeric * 2 + 1) * rate
    THEN
        RAISE EXCEPTION 'Payment conversion amount mismatch'
            USING ERRCODE = '23514';
    END IF;

    RETURN NEW;
END;
$guard$;


CREATE FUNCTION beatscloud_commercial_exchange_rate_guard()
RETURNS trigger LANGUAGE plpgsql AS $guard$
BEGIN

    IF NEW.status = 'FULFILLED' THEN

        IF NOT EXISTS (
            SELECT 1
            FROM app_paymentattempt a
            WHERE a.id = NEW.commercial_fulfilled_attempt_id
                AND a.order_id = NEW.id
                AND a.provider = 'PAYPAL'
                AND a.environment = 'LIVE'
                AND a.currency = 'USD'
                AND a.exchange_rate_clp_per_usd
                    BETWEEN 1 AND 100000
                AND NEW.amount_clp::numeric * 200
                    >= (a.amount_minor::numeric * 2 - 1)
                        * a.exchange_rate_clp_per_usd
                AND NEW.amount_clp::numeric * 200
                    < (a.amount_minor::numeric * 2 + 1)
                        * a.exchange_rate_clp_per_usd
        ) THEN
            RAISE EXCEPTION 'Commercial conversion evidence required'
                USING ERRCODE = '23514';
        END IF;

    END IF;

    RETURN NEW;
END;
$guard$;


CREATE TRIGGER beatscloud_payment_exchange_rate_trigger
BEFORE INSERT OR UPDATE ON app_paymentattempt
FOR EACH ROW
EXECUTE FUNCTION beatscloud_payment_exchange_rate_guard();


CREATE TRIGGER beatscloud_commercial_exchange_rate_trigger
BEFORE INSERT OR UPDATE ON app_paymentorder
FOR EACH ROW
EXECUTE FUNCTION beatscloud_commercial_exchange_rate_guard();

-- Fail the migration if existing commercial deliveries lack evidence.
UPDATE app_paymentorder
SET status = status
WHERE status = 'FULFILLED';
"""


REVERSE = """
DROP TRIGGER beatscloud_commercial_exchange_rate_trigger
ON app_paymentorder;

DROP TRIGGER beatscloud_payment_exchange_rate_trigger
ON app_paymentattempt;

DROP FUNCTION beatscloud_commercial_exchange_rate_guard();
DROP FUNCTION beatscloud_payment_exchange_rate_guard();
"""


class Migration(migrations.Migration):

    dependencies = [
        ("app", "0058_cart_commercial_fulfillment"),
    ]

    operations = [
        migrations.AddField(
            model_name="paymentattempt",
            name="exchange_rate_clp_per_usd",
            field=models.DecimalField(
                max_digits=12,
                decimal_places=6,
                null=True,
                blank=True,
                editable=False,
            ),
        ),
        migrations.RunSQL(FORWARD, REVERSE),
    ]
