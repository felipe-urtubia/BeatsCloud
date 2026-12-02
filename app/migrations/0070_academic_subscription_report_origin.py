"""Allow verified academic PayPal reports, without admitting TEST economic obligations."""
from importlib import import_module
from django.db import migrations


ANCHOR = "    IF NEW.payment_id IS NOT NULL OR NOT EXISTS ("
ACADEMIC = """
    -- Academic origin is separate from the existing commercial branch.
    IF NEW.payment_id IS NULL AND EXISTS (
        SELECT 1 FROM app_paymentorder o
        JOIN app_paymentattempt a ON a.id=o.sandbox_completed_attempt_id AND a.order_id=o.id
        JOIN app_usuario u ON u.__USER_PK__=NEW.artist_id AND u.user_id=o.buyer_id
        JOIN auth_user buyer ON buyer.id=u.user_id
        JOIN app_suscripcion s ON s.__PLAN_PK__=o.subscription_id AND s.user_id=NEW.producer_id
        JOIN app_usuario p ON p.__USER_PK__=NEW.producer_id
        WHERE o.id=NEW.payment_order_id AND o.subscription_id=NEW.subscription_id
          AND u.tipo_usu=1 AND u.cuenta_cerrada_en IS NULL AND buyer.is_active
          AND p.tipo_usu=2 AND u.__USER_PK__<>p.__USER_PK__
          AND o.kind='SUBSCRIPTION' AND o.status='TEST_COMPLETED' AND o.currency='CLP'
          AND o.commercial_fulfilled_at IS NULL AND o.commercial_fulfilled_attempt_id IS NULL
          AND o.amount_clp BETWEEN 1 AND 99999999
          AND a.provider='PAYPAL' AND a.environment='TEST' AND a.currency='USD' AND a.status='CAPTURED'
          AND a.amount_minor BETWEEN 1 AND 999999999999
          AND a.exchange_rate_clp_per_usd BETWEEN 1 AND 100000
          AND a.amount_minor=round(o.amount_clp::numeric * 100 / NULLIF(a.exchange_rate_clp_per_usd, 0))
          AND a.merchant_fingerprint ~ '^[0-9a-f]{64}$'
          AND a.provider_reference ~ '^[A-Za-z0-9_-]{1,64}$'
          AND a.capture_reference ~ '^[A-Za-z0-9_-]{1,64}$'
          AND o.created_at<=a.capture_verified_at AND a.capture_verified_at<=o.sandbox_completed_at
          AND o.sandbox_completed_at<=NEW.created_at AND NEW.created_at<=clock_timestamp()
          AND o.cart_snapshot='[]'::jsonb
          AND jsonb_typeof(o.subscription_snapshot)='object'
          AND jsonb_typeof(o.subscription_snapshot->'detalle')='string'
          AND length(btrim(o.subscription_snapshot->>'detalle'))>0
          AND jsonb_typeof(o.subscription_snapshot->'descripcion')='string'
          AND jsonb_typeof(o.subscription_snapshot->'beneficios')='array'
          AND NOT EXISTS (SELECT 1 FROM jsonb_array_elements(CASE
              WHEN jsonb_typeof(o.subscription_snapshot->'beneficios')='array'
              THEN o.subscription_snapshot->'beneficios' ELSE '[]'::jsonb END) AS benefit(value)
              WHERE jsonb_typeof(benefit.value)<>'string')
          AND o.subscription_snapshot->'precio'=to_jsonb(o.amount_clp)
          AND jsonb_typeof(o.subscription_snapshot->'duracion_cantidad')='number'
          AND CASE WHEN (o.subscription_snapshot->>'duracion_cantidad') ~ '^[0-9]{1,5}$'
              THEN (o.subscription_snapshot->>'duracion_cantidad')::integer BETWEEN 1 AND 32767
              ELSE FALSE END
          AND o.subscription_snapshot->>'duracion_unidad' IN ('meses','anios')
          AND (o.subscription_snapshot - ARRAY['detalle','descripcion','beneficios','precio',
                  'duracion_cantidad','duracion_unidad','penalty_policy','artist_policy_acceptance'])='{}'::jsonb
          AND (o.subscription_snapshot ? 'penalty_policy')=(o.subscription_snapshot ? 'artist_policy_acceptance')
          AND (NOT (o.subscription_snapshot ? 'penalty_policy') OR (
                jsonb_typeof(o.subscription_snapshot->'penalty_policy')='object'
                AND jsonb_typeof(o.subscription_snapshot->'artist_policy_acceptance')='object'
                AND o.subscription_snapshot->'artist_policy_acceptance'->'buyer_id'=to_jsonb(o.buyer_id)
                AND jsonb_typeof(o.subscription_snapshot->'penalty_policy'->'digest')='string'
                AND length(o.subscription_snapshot->'penalty_policy'->>'digest')>0
                AND o.subscription_snapshot->'artist_policy_acceptance'->>'digest'=o.subscription_snapshot->'penalty_policy'->>'digest'
                AND jsonb_typeof(o.subscription_snapshot->'penalty_policy'->'version')='string'
                AND length(o.subscription_snapshot->'penalty_policy'->>'version')>0
                AND o.subscription_snapshot->'artist_policy_acceptance'->>'version'=o.subscription_snapshot->'penalty_policy'->>'version'
          ))
    ) THEN
        RETURN NEW;
    END IF;
"""


def definitions(apps, schema_editor):
    previous = import_module("app.migrations.0062_subscription_report_payment_origin")
    old = previous.FORWARD.split("CREATE TRIGGER beatscloud_paypal_report_guard_trigger", 1)[0].strip()
    if (not old.startswith("CREATE FUNCTION beatscloud_paypal_report_guard()")
            or old.count(ANCHOR) != 1 or not old.endswith("$guard$;")):
        raise RuntimeError("Original PayPal report guard does not match expected structure")
    user_pk = schema_editor.quote_name(apps.get_model("app", "Usuario")._meta.pk.column)
    plan_pk = schema_editor.quote_name(apps.get_model("app", "Suscripcion")._meta.pk.column)
    def render(sql):
        return sql.replace("__USER_PK__", user_pk).replace("__PLAN_PK__", plan_pk)
    new = old.replace(ANCHOR, ACADEMIC + ANCHOR, 1)
    return render(old), render(new)


def replace_guard(schema_editor, expected, replacement):
    # Check the actual function body, not just the migration history. Never disable the trigger.
    with schema_editor.connection.cursor() as cur:
        cur.execute("SELECT prosrc FROM pg_proc WHERE oid=to_regprocedure('beatscloud_paypal_report_guard()')")
        row = cur.fetchone()
        body = expected.split("$guard$", 2)[1].strip()
        if row is None or row[0].strip() != body:
            raise RuntimeError("Existing PayPal report guard differs; review before migrating")
    schema_editor.execute(replacement.replace("CREATE FUNCTION", "CREATE OR REPLACE FUNCTION", 1))


def install(apps, schema_editor):
    old, new = definitions(apps, schema_editor)
    replace_guard(schema_editor, old, new)


def uninstall(apps, schema_editor):
    # Do not orphan academic reports on downgrade. Their evidence is immutable.
    if apps.get_model("app", "SubscriptionReport").objects.using(schema_editor.connection.alias).filter(
            payment_order__status="TEST_COMPLETED").exists():
        raise RuntimeError("Academic reports exist; archival migration required")
    old, new = definitions(apps, schema_editor)
    replace_guard(schema_editor, new, old)


class Migration(migrations.Migration):
    dependencies = [("app", "0069_paypal_subscription_fine_capture")]
    operations = [migrations.RunPython(install, uninstall)]
