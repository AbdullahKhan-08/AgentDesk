"""Drop Under Review: map under_review rows to pending."""

from django.db import migrations, models


def forwards_normalize_under_review(apps, schema_editor):
    RefundRequest = apps.get_model("orders", "RefundRequest")
    RefundRequest.objects.filter(status="under_review").update(
        status="pending",
    )


def backwards_noop(apps, schema_editor):
    # Cannot restore which rows were formerly under_review.
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("orders", "0010_order_delivered_date"),
    ]

    operations = [
        migrations.RunPython(
            forwards_normalize_under_review,
            backwards_noop,
        ),
        migrations.AlterField(
            model_name="refundrequest",
            name="status",
            field=models.CharField(
                choices=[
                    ("pending", "Pending"),
                    ("approved", "Approved"),
                    ("denied", "Denied"),
                ],
                default="pending",
                max_length=20,
            ),
        ),
    ]
