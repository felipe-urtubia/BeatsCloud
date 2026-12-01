import django.db.models.deletion
from django.db import migrations, models


FORWARD = """
CREATE FUNCTION beatscloud_paypal_license_guard()
RETURNS trigger LANGUAGE plpgsql AS $guard$
BEGIN
    IF TG_OP = 'DELETE' THEN

        IF OLD.payment_attempt_id IS NOT NULL THEN
            RAISE EXCEPTION 'PayPal license cannot be deleted'
                USING ERRCODE = '23514';
        END IF;

        RETURN OLD;
    END IF;

    IF TG_OP = 'UPDATE' THEN

        IF OLD.payment_attempt_id IS NOT NULL THEN

            IF NEW IS DISTINCT FROM OLD THEN
                RAISE EXCEPTION 'PayPal license is immutable'
                    USING ERRCODE = '23514';
            END IF;

            RETURN NEW;
        END IF;

        IF NEW.payment_attempt_id IS NOT NULL THEN
            RAISE EXCEPTION 'Legacy license origin cannot be reassigned'
                USING ERRCODE = '23514';
        END IF;
    END IF;

    IF NEW.payment_attempt_id IS NULL THEN
        RETURN NEW;
    END IF;

    IF NEW.transaccion_id IS NOT NULL THEN
        RAISE EXCEPTION 'Conflicting license payment origins'
            USING ERRCODE = '23514';
    END IF;

    IF NOT EXISTS (
        SELECT 1
        FROM app_historialcompra p
        JOIN app_paymentattempt a
            ON a.id = p.payment_attempt_id
        JOIN app_paymentorder o
            ON o.id = a.order_id
        JOIN app_historialventa s
            ON s.payment_attempt_id = a.id
            AND s.track_id = p.track_id
            AND s.comprador_id = o.buyer_id
        WHERE p.id = NEW.compra_id
            AND p.origen_adquisicion = 'paypal'
            AND a.id = NEW.payment_attempt_id
            AND a.provider = 'PAYPAL'
            AND a.environment = 'LIVE'
            AND a.currency = 'USD'
            AND a.status = 'CAPTURED'
            AND a.capture_reference IS NOT NULL
            AND a.capture_verified_at IS NOT NULL
            AND o.kind = 'CART'
            AND o.status IN ('REVIEW_REQUIRED', 'FULFILLED')
            AND NEW.buy_order = 'PP-' || o.public_id::text
            AND a.capture_verified_at >= o.created_at
            AND NEW.issued_at >= a.capture_verified_at
            AND NEW.issued_at <= clock_timestamp()
    ) THEN
        RAISE EXCEPTION 'Invalid commercial license evidence'
            USING ERRCODE = '23514';
    END IF;

    RETURN NEW;
END;
$guard$;

CREATE TRIGGER beatscloud_paypal_license_guard_trigger
BEFORE INSERT OR UPDATE OR DELETE
ON app_licencia
FOR EACH ROW
EXECUTE FUNCTION beatscloud_paypal_license_guard();
"""


REVERSE = """
DROP TRIGGER beatscloud_paypal_license_guard_trigger
ON app_licencia;

DROP FUNCTION beatscloud_paypal_license_guard();
"""


class Migration(migrations.Migration):

    dependencies = [
        ("app", "0056_commercial_payment_history"),
    ]

    operations = [
        migrations.AlterField(
            model_name="licencia",
            name="transaccion",
            field=models.ForeignKey(
                to="app.webpaytransaction",
                on_delete=django.db.models.deletion.PROTECT,
                null=True,
                blank=True,
                related_name="licencias",
            ),
        ),
        migrations.AddField(
            model_name="licencia",
            name="payment_attempt",
            field=models.ForeignKey(
                to="app.paymentattempt",
                on_delete=django.db.models.deletion.PROTECT,
                null=True,
                blank=True,
                editable=False,
                related_name="licenses",
            ),
        ),
        migrations.AddConstraint(
            model_name="licencia",
            constraint=models.CheckConstraint(
                condition=(
                    models.Q(
                        transaccion__isnull=False,
                        payment_attempt__isnull=True,
                    )
                    | models.Q(
                        transaccion__isnull=True,
                        payment_attempt__isnull=False,
                    )
                ),
                name="license_exactly_one_payment_origin",
            ),
        ),
        migrations.RunSQL(FORWARD, REVERSE),
    ]
