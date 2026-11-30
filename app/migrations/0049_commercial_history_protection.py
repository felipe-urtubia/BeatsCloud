from django.db import migrations

FORWARD = """
CREATE FUNCTION beatscloud_acceptance_history_guard()
RETURNS trigger LANGUAGE plpgsql AS $guard$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'Contractual acceptance history cannot be deleted' USING ERRCODE = '23514';
    END IF;
    IF NEW.id IS DISTINCT FROM OLD.id OR NEW.accepted_at IS DISTINCT FROM OLD.accepted_at THEN
        RAISE EXCEPTION 'Contractual acceptance identity and timestamp are immutable' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$guard$;
CREATE TRIGGER beatscloud_acceptance_history_guard_trigger
BEFORE UPDATE OR DELETE ON app_subscriptionpenaltypolicyacceptance
FOR EACH ROW EXECUTE FUNCTION beatscloud_acceptance_history_guard();

CREATE FUNCTION beatscloud_fine_attempt_delete_guard()
RETURNS trigger LANGUAGE plpgsql AS $guard$
BEGIN
    RAISE EXCEPTION 'Fine attempt history cannot be deleted' USING ERRCODE = '23514';
    RETURN NULL;
END;
$guard$;
CREATE TRIGGER beatscloud_fine_attempt_delete_guard_trigger
BEFORE DELETE ON app_subscriptionfinepayment
FOR EACH ROW EXECUTE FUNCTION beatscloud_fine_attempt_delete_guard();
"""

REVERSE = """
DROP TRIGGER beatscloud_fine_attempt_delete_guard_trigger ON app_subscriptionfinepayment;
DROP FUNCTION beatscloud_fine_attempt_delete_guard();
DROP TRIGGER beatscloud_acceptance_history_guard_trigger ON app_subscriptionpenaltypolicyacceptance;
DROP FUNCTION beatscloud_acceptance_history_guard();
"""


class Migration(migrations.Migration):
    dependencies = [("app", "0048_fine_attempt_immutable")]
    operations = [migrations.RunSQL(FORWARD, REVERSE)]
