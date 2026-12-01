from django.db import migrations


FORWARD = """
CREATE FUNCTION beatscloud_sandbox_order_guard()
RETURNS trigger LANGUAGE plpgsql AS $guard$
DECLARE
    evidence app_paymentattempt%ROWTYPE;
BEGIN
    IF TG_OP = 'DELETE' THEN
        IF OLD.status = 'TEST_COMPLETED' THEN
            RAISE EXCEPTION 'Completed Sandbox order cannot be deleted'
                USING ERRCODE = '23514';
        END IF;

        RETURN OLD;
    END IF;

    IF TG_OP = 'UPDATE' THEN
        IF OLD.status = 'TEST_COMPLETED'
            AND NEW IS DISTINCT FROM OLD THEN
            RAISE EXCEPTION 'Completed Sandbox order is immutable'
                USING ERRCODE = '23514';
        END IF;
    END IF;

    IF NEW.status <> 'TEST_COMPLETED' THEN
        RETURN NEW;
    END IF;

    IF TG_OP = 'INSERT' THEN
        RAISE EXCEPTION 'Sandbox order requires a previous reservation'
            USING ERRCODE = '23514';
    END IF;

    IF OLD.status NOT IN ('REVIEW_REQUIRED', 'TEST_COMPLETED') THEN
        RAISE EXCEPTION 'Invalid Sandbox completion transition'
            USING ERRCODE = '23514';
    END IF;

    IF ROW(
        NEW.id,
        NEW.public_id,
        NEW.buyer_id,
        NEW.kind,
        NEW.amount_clp,
        NEW.currency,
        NEW.subscription_id,
        NEW.cart_snapshot,
        NEW.subscription_snapshot,
        NEW.created_at
    ) IS DISTINCT FROM ROW(
        OLD.id,
        OLD.public_id,
        OLD.buyer_id,
        OLD.kind,
        OLD.amount_clp,
        OLD.currency,
        OLD.subscription_id,
        OLD.cart_snapshot,
        OLD.subscription_snapshot,
        OLD.created_at
    ) THEN
        RAISE EXCEPTION 'Original order terms cannot change at completion'
            USING ERRCODE = '23514';
    END IF;

    SELECT *
    INTO evidence
    FROM app_paymentattempt
    WHERE id = NEW.sandbox_completed_attempt_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Sandbox capture evidence is missing'
            USING ERRCODE = '23514';
    END IF;

    IF evidence.order_id IS DISTINCT FROM NEW.id
        OR evidence.provider IS DISTINCT FROM 'PAYPAL'
        OR evidence.environment IS DISTINCT FROM 'TEST'
        OR evidence.currency IS DISTINCT FROM 'USD'
        OR evidence.status IS DISTINCT FROM 'CAPTURED'
        OR evidence.amount_minor <= 0
        OR evidence.provider_reference IS NULL
        OR evidence.provider_reference !~ '^[A-Za-z0-9_-]{1,64}$'
        OR evidence.capture_reference IS NULL
        OR evidence.capture_reference !~ '^[A-Za-z0-9_-]{1,64}$'
        OR evidence.capture_verified_at IS NULL
        OR NEW.sandbox_completed_at IS NULL
        OR evidence.capture_verified_at < NEW.created_at
        OR NEW.sandbox_completed_at < evidence.capture_verified_at
        OR NEW.sandbox_completed_at > clock_timestamp()
    THEN
        RAISE EXCEPTION 'Invalid Sandbox completion evidence'
            USING ERRCODE = '23514';
    END IF;

    IF OLD.status <> 'TEST_COMPLETED' THEN
        -- Serialize concurrent changes to the capture evidence.
        UPDATE app_paymentattempt
        SET status = status
        WHERE id = evidence.id;
    END IF;

    RETURN NEW;
END;
$guard$;


CREATE FUNCTION beatscloud_sandbox_attempt_guard()
RETURNS trigger LANGUAGE plpgsql AS $guard$
BEGIN
    IF EXISTS (
        SELECT 1
        FROM app_paymentorder
        WHERE sandbox_completed_attempt_id = OLD.id
            AND status = 'TEST_COMPLETED'
    ) THEN

        IF TG_OP = 'DELETE' THEN
            RAISE EXCEPTION 'Sandbox capture evidence cannot be deleted'
                USING ERRCODE = '23514';
        END IF;

        IF NEW IS DISTINCT FROM OLD THEN
            RAISE EXCEPTION 'Sandbox capture evidence is immutable'
                USING ERRCODE = '23514';
        END IF;

    END IF;

    IF TG_OP = 'DELETE' THEN
        RETURN OLD;
    END IF;

    RETURN NEW;
END;
$guard$;


CREATE TRIGGER beatscloud_sandbox_order_guard_trigger
BEFORE INSERT OR UPDATE OR DELETE
ON app_paymentorder
FOR EACH ROW
EXECUTE FUNCTION beatscloud_sandbox_order_guard();


CREATE TRIGGER beatscloud_sandbox_attempt_guard_trigger
BEFORE UPDATE OR DELETE
ON app_paymentattempt
FOR EACH ROW
EXECUTE FUNCTION beatscloud_sandbox_attempt_guard();


-- Validate any completed orders created before this migration.
UPDATE app_paymentorder
SET status = status
WHERE status = 'TEST_COMPLETED';
"""


REVERSE = """
DROP TRIGGER beatscloud_sandbox_attempt_guard_trigger
ON app_paymentattempt;

DROP TRIGGER beatscloud_sandbox_order_guard_trigger
ON app_paymentorder;

DROP FUNCTION beatscloud_sandbox_attempt_guard();
DROP FUNCTION beatscloud_sandbox_order_guard();
"""


class Migration(migrations.Migration):

    dependencies = [
        ("app", "0053_paypal_sandbox_completion"),
    ]

    operations = [
        migrations.RunSQL(FORWARD, REVERSE),
    ]
