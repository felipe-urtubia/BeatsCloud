import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("app", "0052_paypal_capture_evidence"),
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
                ],
                default="OPEN",
                max_length=20,
            ),
        ),
        migrations.AddField(
            model_name="paymentorder",
            name="sandbox_completed_at",
            field=models.DateTimeField(
                null=True, blank=True, editable=False,
            ),
        ),
        migrations.AddField(
            model_name="paymentorder",
            name="sandbox_completed_attempt",
            field=models.OneToOneField(
                to="app.paymentattempt",
                on_delete=django.db.models.deletion.PROTECT,
                null=True,
                blank=True,
                editable=False,
                related_name="sandbox_completed_order",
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
                    ]
                ),
                name="payment_order_status_valid",
            ),
        ),
        migrations.AddConstraint(
            model_name="paymentorder",
            constraint=models.CheckConstraint(
                condition=(
                    models.Q(
                        status="TEST_COMPLETED",
                        sandbox_completed_at__isnull=False,
                        sandbox_completed_attempt__isnull=False,
                    )
                    | (
                        ~models.Q(status="TEST_COMPLETED")
                        & models.Q(
                            sandbox_completed_at__isnull=True,
                            sandbox_completed_attempt__isnull=True,
                        )
                    )
                ),
                name="payment_order_sandbox_completion_valid",
            ),
        ),
    ]
