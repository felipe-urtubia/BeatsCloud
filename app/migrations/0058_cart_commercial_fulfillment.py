import django.db.models.deletion
from django.db import migrations, models


FORWARD = """
CREATE FUNCTION beatscloud_commercial_fulfillment_guard()
RETURNS trigger LANGUAGE plpgsql AS $guard$
DECLARE
    evidence app_paymentattempt%ROWTYPE;
    expected_count integer;
BEGIN
    IF TG_OP = 'DELETE' THEN
        IF OLD.status = 'FULFILLED' THEN
            RAISE EXCEPTION 'Fulfilled commercial order cannot be deleted'
                USING ERRCODE = '23514';
        END IF;

        RETURN OLD;
    END IF;

    IF TG_OP = 'UPDATE' THEN
        IF OLD.status = 'FULFILLED' THEN
            IF NEW IS DISTINCT FROM OLD THEN
                RAISE EXCEPTION 'Fulfilled commercial order is immutable'
                    USING ERRCODE = '23514';
            END IF;

            RETURN NEW;
        END IF;
    END IF;

    IF NEW.status <> 'FULFILLED' THEN
        RETURN NEW;
    END IF;

    IF TG_OP = 'INSERT' THEN
        RAISE EXCEPTION 'Commercial order requires previous reservation'
            USING ERRCODE = '23514';
    END IF;

    IF OLD.status <> 'REVIEW_REQUIRED'
        OR NEW.kind <> 'CART'
    THEN
        RAISE EXCEPTION 'Invalid commercial fulfillment transition'
            USING ERRCODE = '23514';
    END IF;

    SELECT *
    INTO evidence
    FROM app_paymentattempt
    WHERE id = NEW.commercial_fulfilled_attempt_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Commercial capture required'
            USING ERRCODE = '23514';
    END IF;

    IF evidence.order_id IS DISTINCT FROM NEW.id
        OR evidence.provider <> 'PAYPAL'
        OR evidence.environment <> 'LIVE'
        OR evidence.currency <> 'USD'
        OR evidence.status <> 'CAPTURED'
        OR evidence.capture_reference IS NULL
        OR evidence.capture_verified_at IS NULL
        OR NEW.commercial_fulfilled_at IS NULL
        OR evidence.capture_verified_at < NEW.created_at
        OR NEW.commercial_fulfilled_at < evidence.capture_verified_at
        OR NEW.commercial_fulfilled_at > clock_timestamp()
    THEN
        RAISE EXCEPTION 'Invalid commercial capture evidence'
            USING ERRCODE = '23514';
    END IF;

    IF jsonb_typeof(NEW.cart_snapshot) IS DISTINCT FROM 'array' THEN
        RAISE EXCEPTION 'Invalid commercial cart'
            USING ERRCODE = '23514';
    END IF;

    expected_count := jsonb_array_length(NEW.cart_snapshot);

    IF expected_count <= 0
        OR (
            SELECT count(*)
            FROM app_historialcompra
            WHERE payment_attempt_id = evidence.id
        ) <> expected_count
        OR (
            SELECT count(*)
            FROM app_historialventa
            WHERE payment_attempt_id = evidence.id
        ) <> expected_count
        OR (
            SELECT count(*)
            FROM app_licencia
            WHERE payment_attempt_id = evidence.id
        ) <> expected_count
    THEN
        RAISE EXCEPTION 'Commercial delivery is incomplete'
            USING ERRCODE = '23514';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM jsonb_array_elements(NEW.cart_snapshot) AS item
        WHERE NOT EXISTS (
            SELECT 1
            FROM app_historialcompra p
            JOIN app_historialventa s
                ON s.payment_attempt_id = p.payment_attempt_id
                AND s.track_id = p.track_id
            JOIN app_licencia l
                ON l.compra_id = p.id
                AND l.payment_attempt_id = evidence.id
            WHERE p.payment_attempt_id = evidence.id
                AND p.origen_adquisicion = 'paypal'
                AND item->'track_id' = to_jsonb(p.track_id)
                AND item->'precio' = to_jsonb(s.precio)
                AND s.comprador_id = NEW.buyer_id
                AND l.transaccion_id IS NULL
                AND l.buy_order = 'PP-' || NEW.public_id::text
        )
    ) THEN
        RAISE EXCEPTION 'Missing purchase, sale or license'
            USING ERRCODE = '23514';
    END IF;

    RETURN NEW;
END;
$guard$;

CREATE TRIGGER beatscloud_commercial_fulfillment_guard_trigger
BEFORE INSERT OR UPDATE OR DELETE
ON app_paymentorder
FOR EACH ROW
EXECUTE FUNCTION beatscloud_commercial_fulfillment_guard();
"""


REVERSE = """
DROP TRIGGER beatscloud_commercial_fulfillment_guard_trigger
ON app_paymentorder;

DROP FUNCTION beatscloud_commercial_fulfillment_guard();
"""


class Migration(migrations.Migration):

    dependencies = [
        ("app", "0057_multiprovider_license"),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name="paymentorder",
            name="payment_order_status_valid",
        ),
        migrations.AlterField(
            model_name="paymentorder",
            name="status",
            field=models.CharField(
                choices=[
                    ("OPEN", "Abierto"),
                    ("REVIEW_REQUIRED", "En revision"),
                    ("CANCELLED", "Cancelado"),
                    ("TEST_COMPLETED", "Prueba completada"),
                    ("FULFILLED", "Entregado"),
                ],
                default="OPEN",
                max_length=20,
            ),
        ),
        migrations.AddField(
            model_name="paymentorder",
            name="commercial_fulfilled_at",
            field=models.DateTimeField(
                null=True, blank=True, editable=False,
            ),
        ),
        migrations.AddField(
            model_name="paymentorder",
            name="commercial_fulfilled_attempt",
            field=models.OneToOneField(
                to="app.paymentattempt",
                on_delete=django.db.models.deletion.PROTECT,
                null=True,
                blank=True,
                editable=False,
                related_name="commercial_fulfilled_order",
            ),
        ),
        migrations.AddConstraint(
            model_name="paymentorder",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    status__in=[
                        "OPEN",
                        "REVIEW_REQUIRED",
                        "CANCELLED",
                        "TEST_COMPLETED",
                        "FULFILLED",
                    ],
                ),
                name="payment_order_status_valid",
            ),
        ),
        migrations.AddConstraint(
            model_name="paymentorder",
            constraint=models.CheckConstraint(
                condition=(
                    models.Q(
                        status="FULFILLED",
                        kind="CART",
                        commercial_fulfilled_at__isnull=False,
                        commercial_fulfilled_attempt__isnull=False,
                    )
                    | (
                        ~models.Q(status="FULFILLED")
                        & models.Q(
                            commercial_fulfilled_at__isnull=True,
                            commercial_fulfilled_attempt__isnull=True,
                        )
                    )
                ),
                name="payment_order_commercial_fulfillment_valid",
            ),
        ),
        migrations.RunSQL(FORWARD, REVERSE),
    ]
