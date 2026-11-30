from django.db import migrations, models


FORWARD = r"""
DO $guard$
BEGIN
    IF EXISTS (
        SELECT version
        FROM app_subscriptionpenaltypolicyacceptance
        GROUP BY version
        HAVING COUNT(DISTINCT (digest, policy_text, fine_amount_clp)) > 1
    ) THEN
        RAISE EXCEPTION 'Conflicting historical policy versions; manual review required';
    END IF;
END;
$guard$;

INSERT INTO app_subscriptionpenaltypolicyversion
    (version, digest, policy_text, fine_amount_clp)
SELECT DISTINCT version, digest, policy_text, fine_amount_clp
FROM app_subscriptionpenaltypolicyacceptance;

CREATE FUNCTION beatscloud_penalty_version_immutable()
RETURNS trigger LANGUAGE plpgsql AS $guard$
BEGIN
    RAISE EXCEPTION 'Contractual policy version is immutable'
        USING ERRCODE = '23514';
    RETURN NULL;
END;
$guard$;

CREATE TRIGGER beatscloud_penalty_version_guard
BEFORE UPDATE OR DELETE ON app_subscriptionpenaltypolicyversion
FOR EACH ROW EXECUTE FUNCTION beatscloud_penalty_version_immutable();

CREATE FUNCTION beatscloud_penalty_acceptance_guard()
RETURNS trigger LANGUAGE plpgsql AS $guard$
BEGIN
    IF TG_OP = 'UPDATE' THEN
        IF NEW.version IS DISTINCT FROM OLD.version
            OR NEW.digest IS DISTINCT FROM OLD.digest
            OR NEW.policy_text IS DISTINCT FROM OLD.policy_text
            OR NEW.fine_amount_clp IS DISTINCT FROM OLD.fine_amount_clp
            OR NEW.producer_id IS DISTINCT FROM OLD.producer_id
        THEN
            RAISE EXCEPTION 'Accepted contractual terms are immutable'
                USING ERRCODE = '23514';
        END IF;
        RETURN NEW;
    END IF;

    INSERT INTO app_subscriptionpenaltypolicyversion
        (version, digest, policy_text, fine_amount_clp)
    VALUES (NEW.version, NEW.digest, NEW.policy_text, NEW.fine_amount_clp)
    ON CONFLICT (version) DO NOTHING;

    IF NOT EXISTS (
        SELECT 1 FROM app_subscriptionpenaltypolicyversion AS v
        WHERE v.version = NEW.version
            AND v.digest = NEW.digest
            AND v.policy_text = NEW.policy_text
            AND v.fine_amount_clp = NEW.fine_amount_clp
    ) THEN
        RAISE EXCEPTION 'Conflicting contractual policy version'
            USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$guard$;

CREATE TRIGGER beatscloud_penalty_acceptance_guard_trigger
BEFORE INSERT OR UPDATE ON app_subscriptionpenaltypolicyacceptance
FOR EACH ROW EXECUTE FUNCTION beatscloud_penalty_acceptance_guard();
"""

REVERSE = """
DROP TRIGGER beatscloud_penalty_acceptance_guard_trigger ON app_subscriptionpenaltypolicyacceptance;
DROP FUNCTION beatscloud_penalty_acceptance_guard();
DROP TRIGGER beatscloud_penalty_version_guard ON app_subscriptionpenaltypolicyversion;
DROP FUNCTION beatscloud_penalty_version_immutable();
"""


class Migration(migrations.Migration):
    dependencies = [('app', '0045_webpay_payment_origin_immutable')]
    operations = [
        migrations.CreateModel(
            name='SubscriptionPenaltyPolicyVersion',
            fields=[
                ('version', models.CharField(max_length=80, primary_key=True, serialize=False)),
                ('digest', models.CharField(max_length=64)),
                ('policy_text', models.TextField(max_length=10000)),
                ('fine_amount_clp', models.PositiveBigIntegerField()),
            ],
        ),
        migrations.RunSQL(FORWARD, REVERSE),
    ]
