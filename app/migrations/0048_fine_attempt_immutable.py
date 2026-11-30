from django.db import migrations


FORWARD = """
CREATE FUNCTION beatscloud_fine_attempt_immutable()
RETURNS trigger LANGUAGE plpgsql AS $guard$
BEGIN
    IF NEW.id IS DISTINCT FROM OLD.id
        OR NEW.resolution_id IS DISTINCT FROM OLD.resolution_id
        OR NEW.payer_id IS DISTINCT FROM OLD.payer_id
        OR NEW.amount_clp IS DISTINCT FROM OLD.amount_clp
        OR NEW.payment_environment IS DISTINCT FROM OLD.payment_environment
        OR NEW.payment_merchant_fingerprint IS DISTINCT FROM OLD.payment_merchant_fingerprint
        OR NEW.buy_order IS DISTINCT FROM OLD.buy_order
        OR NEW.session_id IS DISTINCT FROM OLD.session_id
        OR NEW.created_at IS DISTINCT FROM OLD.created_at
        OR (OLD.webpay_token IS NOT NULL AND NEW.webpay_token IS DISTINCT FROM OLD.webpay_token)
        OR (OLD.webpay_token IS NULL AND NEW.webpay_token IS NOT NULL
            AND NOT (OLD.status = 'STARTING' AND NEW.status = 'PENDING'))
        OR (OLD.status IN ('AUTHORIZED', 'CANCELLED') AND (
            NEW.status IS DISTINCT FROM OLD.status
            OR NEW.provider_authorization_code IS DISTINCT FROM OLD.provider_authorization_code
            OR NEW.authorized_at IS DISTINCT FROM OLD.authorized_at))
        OR (NEW.status IS DISTINCT FROM OLD.status AND NOT (
            (OLD.status = 'STARTING' AND NEW.status IN ('PENDING', 'REVIEW_REQUIRED'))
            OR (OLD.status = 'PENDING' AND NEW.status = 'REVIEW_REQUIRED')
            OR (OLD.status = 'REVIEW_REQUIRED' AND NEW.status IN ('AUTHORIZED', 'CANCELLED'))
        ))
    THEN
        RAISE EXCEPTION 'Fine attempt identity or transition is immutable'
            USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$guard$;
CREATE TRIGGER beatscloud_fine_attempt_guard
BEFORE UPDATE ON app_subscriptionfinepayment
FOR EACH ROW EXECUTE FUNCTION beatscloud_fine_attempt_immutable();
"""

REVERSE = """
DROP TRIGGER IF EXISTS beatscloud_fine_attempt_guard ON app_subscriptionfinepayment;
DROP FUNCTION IF EXISTS beatscloud_fine_attempt_immutable();
"""


class Migration(migrations.Migration):
    dependencies = [("app", "0047_subscription_fine_payment")]
    operations = [migrations.RunSQL(FORWARD, REVERSE)]
