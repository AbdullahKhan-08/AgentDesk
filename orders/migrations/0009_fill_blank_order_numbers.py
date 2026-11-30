from django.db import migrations


def fill_blank_order_numbers(apps, schema_editor):
    Order = apps.get_model("orders", "Order")
    for order in Order.objects.filter(order_number="").iterator():
        order.order_number = f"ORD-{order.pk}"
        order.save(update_fields=["order_number"])


class Migration(migrations.Migration):

    dependencies = [
        ("orders", "0008_order_order_number"),
    ]

    operations = [
        migrations.RunPython(
            fill_blank_order_numbers,
            migrations.RunPython.noop,
        ),
    ]
