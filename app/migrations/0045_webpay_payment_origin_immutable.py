from django.db import migrations


def install_guard(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        raise RuntimeError("La proteccion requiere PostgreSQL.")

    schema_editor.execute('''
        CREATE FUNCTION beatscloud_webpay_origin_immutable()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $guard$
        BEGIN
            IF NEW.payment_environment
                IS DISTINCT FROM OLD.payment_environment
                OR NEW.payment_merchant_fingerprint
                IS DISTINCT FROM OLD.payment_merchant_fingerprint
            THEN
                RAISE EXCEPTION 'Webpay payment origin is immutable'
                    USING ERRCODE = '23514';
            END IF;

            RETURN NEW;
        END;
        $guard$;
    ''')

    schema_editor.execute('''
        CREATE TRIGGER beatscloud_webpay_origin_guard
        BEFORE UPDATE ON app_webpaytransaction
        FOR EACH ROW
        EXECUTE FUNCTION beatscloud_webpay_origin_immutable();
    ''')


def remove_guard(apps, schema_editor):
    schema_editor.execute('''
        DROP TRIGGER IF EXISTS beatscloud_webpay_origin_guard
        ON app_webpaytransaction;
    ''')

    schema_editor.execute('''
        DROP FUNCTION IF EXISTS beatscloud_webpay_origin_immutable();
    ''')


class Migration(migrations.Migration):
    dependencies = [
        ("app", "0044_webpay_payment_origin_constraint"),
    ]

    operations = [
        migrations.RunPython(install_guard, remove_guard),
    ]
