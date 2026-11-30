import django.db.models.deletion
from django.db import migrations, models


def assign_nulls_to_coolbreeze(apps, schema_editor):
    Company = apps.get_model("accounts", "Company")
    Product = apps.get_model("orders", "Product")
    Order = apps.get_model("orders", "Order")
    RefundRequest = apps.get_model("orders", "RefundRequest")

    coolbreeze, _ = Company.objects.get_or_create(name="CoolBreeze AC")
    Product.objects.filter(company__isnull=True).update(company=coolbreeze)
    Order.objects.filter(company__isnull=True).update(company=coolbreeze)
    RefundRequest.objects.filter(company__isnull=True).update(company=coolbreeze)


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0001_initial"),
        ("orders", "0006_add_company_fk"),
    ]

    operations = [
        migrations.RunPython(
            assign_nulls_to_coolbreeze,
            migrations.RunPython.noop,
        ),
        migrations.AlterField(
            model_name="product",
            name="company",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name="products",
                to="accounts.company",
            ),
        ),
        migrations.AlterField(
            model_name="order",
            name="company",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name="orders",
                to="accounts.company",
            ),
        ),
        migrations.AlterField(
            model_name="refundrequest",
            name="company",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name="refund_requests",
                to="accounts.company",
            ),
        ),
    ]
