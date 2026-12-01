import django.db.models.deletion
from django.db import migrations, models


FORWARD = """
CREATE FUNCTION beatscloud_paypal_history_guard()
RETURNS trigger LANGUAGE plpgsql AS $guard$
DECLARE
    buyer bigint;
    snapshot jsonb;
BEGIN
    IF TG_OP = 'DELETE' THEN
        IF OLD.payment_attempt_id IS NOT NULL THEN
            RAISE EXCEPTION 'Commercial payment history cannot be deleted'
                USING ERRCODE = '23514';
        END IF;

        RETURN OLD;
    END IF;

    IF TG_OP = 'UPDATE' THEN
        IF OLD.payment_attempt_id IS NOT NULL THEN
            IF NEW IS DISTINCT FROM OLD THEN
                RAISE EXCEPTION 'Commercial payment history is immutable'
                    USING ERRCODE = '23514';
            END IF;

            RETURN NEW;
        END IF;

        IF NEW.payment_attempt_id IS NOT NULL THEN
            RAISE EXCEPTION 'Historical purchase origin cannot be reassigned'
                USING ERRCODE = '23514';
        END IF;
    END IF;

    IF NEW.payment_attempt_id IS NULL THEN
        RETURN NEW;
    END IF;

    SELECT o.buyer_id, o.cart_snapshot
    INTO buyer, snapshot
    FROM app_paymentattempt a
    JOIN app_paymentorder o ON o.id = a.order_id
    WHERE a.id = NEW.payment_attempt_id
        AND a.provider = 'PAYPAL'
        AND a.environment = 'LIVE'
        AND a.currency = 'USD'
        AND a.status = 'CAPTURED'
        AND a.capture_reference IS NOT NULL
        AND a.capture_verified_at IS NOT NULL
        AND a.capture_verified_at <= clock_timestamp()
        AND a.capture_verified_at >= o.created_at
        AND o.kind = 'CART'
        AND o.status = 'REVIEW_REQUIRED';

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Verified commercial capture required'
            USING ERRCODE = '23514';
    END IF;

    IF jsonb_typeof(snapshot) IS DISTINCT FROM 'array' THEN
        RAISE EXCEPTION 'Invalid commercial order snapshot'
            USING ERRCODE = '23514';
    END IF;

    IF TG_TABLE_NAME = 'app_historialcompra' THEN

        IF NOT EXISTS (
            SELECT 1
            FROM app_usuario
            WHERE __PROFILE_PK__ = NEW.usuario_id
                AND user_id = buyer
        ) THEN
            RAISE EXCEPTION 'Purchase buyer mismatch'
                USING ERRCODE = '23514';
        END IF;

        IF NOT EXISTS (
            SELECT 1
            FROM jsonb_array_elements(snapshot) AS item
            WHERE item->'track_id' = to_jsonb(NEW.track_id)
        ) THEN
            RAISE EXCEPTION 'Purchase track mismatch'
                USING ERRCODE = '23514';
        END IF;

    ELSIF TG_TABLE_NAME = 'app_historialventa' THEN

        IF NEW.comprador_id IS DISTINCT FROM buyer THEN
            RAISE EXCEPTION 'Sale buyer mismatch'
                USING ERRCODE = '23514';
        END IF;

        IF NOT EXISTS (
            SELECT 1
            FROM jsonb_array_elements(snapshot) AS item
            WHERE item->'track_id' = to_jsonb(NEW.track_id)
                AND item->'precio' = to_jsonb(NEW.precio)
        ) THEN
            RAISE EXCEPTION 'Sale track or amount mismatch'
                USING ERRCODE = '23514';
        END IF;

    END IF;

    RETURN NEW;
END;
$guard$;

CREATE TRIGGER beatscloud_paypal_purchase_history_trigger
BEFORE INSERT OR UPDATE OR DELETE ON app_historialcompra
FOR EACH ROW
EXECUTE FUNCTION beatscloud_paypal_history_guard();

CREATE TRIGGER beatscloud_paypal_sale_history_trigger
BEFORE INSERT OR UPDATE OR DELETE ON app_historialventa
FOR EACH ROW
EXECUTE FUNCTION beatscloud_paypal_history_guard();
"""

REVERSE = """
DROP TRIGGER beatscloud_paypal_sale_history_trigger
ON app_historialventa;

DROP TRIGGER beatscloud_paypal_purchase_history_trigger
ON app_historialcompra;

DROP FUNCTION beatscloud_paypal_history_guard();
"""


def install_guards(apps, schema_editor):
    profile = apps.get_model("app", "Usuario")
    column = schema_editor.quote_name(profile._meta.pk.column)

    schema_editor.execute(
        FORWARD.replace("__PROFILE_PK__", column)
    )


def remove_guards(apps, schema_editor):
    schema_editor.execute(REVERSE)


class Migration(migrations.Migration):

    dependencies = [
        ("app", "0055_payment_evidence_immutable"),
    ]

    operations = [
        migrations.AlterField(
            model_name="historialcompra",
            name="origen_adquisicion",
            field=models.CharField(
                choices=[
                    ("unknown", "Desconocido"),
                    ("free", "Gratuito"),
                    ("webpay", "Webpay"),
                    ("paypal", "PayPal"),
                ],
                default="unknown",
                editable=False,
                max_length=16,
            ),
        ),
        migrations.AddField(
            model_name="historialcompra",
            name="payment_attempt",
            field=models.ForeignKey(
                to="app.paymentattempt",
                on_delete=django.db.models.deletion.PROTECT,
                null=True,
                blank=True,
                editable=False,
                related_name="commercial_purchases",
            ),
        ),
        migrations.AddField(
            model_name="historialventa",
            name="payment_attempt",
            field=models.ForeignKey(
                to="app.paymentattempt",
                on_delete=django.db.models.deletion.PROTECT,
                null=True,
                blank=True,
                editable=False,
                related_name="commercial_sales",
            ),
        ),
        migrations.AddConstraint(
            model_name="historialcompra",
            constraint=models.CheckConstraint(
                condition=(
                    models.Q(
                        origen_adquisicion="paypal",
                        payment_attempt__isnull=False,
                    )
                    | (
                        ~models.Q(origen_adquisicion="paypal")
                        & models.Q(payment_attempt__isnull=True)
                    )
                ),
                name="purchase_paypal_origin_valid",
            ),
        ),
        migrations.AddConstraint(
            model_name="historialcompra",
            constraint=models.UniqueConstraint(
                fields=["payment_attempt", "track"],
                name="purchase_attempt_track_unique",
            ),
        ),
        migrations.AddConstraint(
            model_name="historialventa",
            constraint=models.UniqueConstraint(
                fields=["payment_attempt", "track"],
                name="sale_attempt_track_unique",
            ),
        ),
        migrations.RunPython(
            install_guards,
            remove_guards,
        ),
    ]
