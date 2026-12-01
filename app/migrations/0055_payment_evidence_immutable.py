from django.db import migrations


FORWARD = """
CREATE FUNCTION beatscloud_payment_order_terms_guard()
RETURNS trigger LANGUAGE plpgsql AS $guard$
BEGIN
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
        RAISE EXCEPTION 'Original payment order terms are immutable'
            USING ERRCODE = '23514';
    END IF;

    RETURN NEW;
END;
$guard$;


CREATE FUNCTION beatscloud_payment_attempt_identity_guard()
RETURNS trigger LANGUAGE plpgsql AS $guard$
BEGIN
    IF TG_OP = 'DELETE' THEN

        IF OLD.status = 'CAPTURED' THEN
            RAISE EXCEPTION 'Verified capture cannot be deleted'
                USING ERRCODE = '23514';
        END IF;

        RETURN OLD;
    END IF;

    IF ROW(
        NEW.id,
        NEW.public_id,
        NEW.order_id,
        NEW.provider,
        NEW.environment,
        NEW.merchant_fingerprint,
        NEW.currency,
        NEW.amount_minor,
        NEW.created_at
    ) IS DISTINCT FROM ROW(
        OLD.id,
        OLD.public_id,
        OLD.order_id,
        OLD.provider,
        OLD.environment,
        OLD.merchant_fingerprint,
        OLD.currency,
        OLD.amount_minor,
        OLD.created_at
    ) THEN
        RAISE EXCEPTION 'Payment attempt identity is immutable'
            USING ERRCODE = '23514';
    END IF;

    IF OLD.provider_reference IS NOT NULL
        AND NEW.provider_reference IS DISTINCT FROM OLD.provider_reference
    THEN
        RAISE EXCEPTION 'Provider reference is immutable'
            USING ERRCODE = '23514';
    END IF;

    IF OLD.status = 'CAPTURED'
        AND NEW IS DISTINCT FROM OLD
    THEN
        RAISE EXCEPTION 'Verified capture is immutable'
            USING ERRCODE = '23514';
    END IF;

    RETURN NEW;
END;
$guard$;


CREATE TRIGGER beatscloud_payment_order_terms_guard_trigger
BEFORE UPDATE ON app_paymentorder
FOR EACH ROW
EXECUTE FUNCTION beatscloud_payment_order_terms_guard();


CREATE TRIGGER beatscloud_payment_attempt_identity_guard_trigger
BEFORE UPDATE OR DELETE ON app_paymentattempt
FOR EACH ROW
EXECUTE FUNCTION beatscloud_payment_attempt_identity_guard();
"""


REVERSE = """
DROP TRIGGER beatscloud_payment_attempt_identity_guard_trigger
ON app_paymentattempt;

DROP TRIGGER beatscloud_payment_order_terms_guard_trigger
ON app_paymentorder;

DROP FUNCTION beatscloud_payment_attempt_identity_guard();
DROP FUNCTION beatscloud_payment_order_terms_guard();
"""


class Migration(migrations.Migration):

    dependencies = [
        ("app", "0054_sandbox_evidence_integrity"),
    ]

    operations = [
        migrations.RunSQL(FORWARD, REVERSE),
    ]
