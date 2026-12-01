"""Normalise Order.status to canonical choice keys."""

from django.db import migrations


_ALIASES = {
    "pending": "pending",
    "dispatched": "dispatched",
    "delivered": "delivered",
    "cancelled": "cancelled",
    "canceled": "cancelled",
}


def forwards_normalize_order_status(apps, schema_editor):
    Order = apps.get_model("orders", "Order")
    for order in Order.objects.all().iterator():
        raw = " ".join(str(order.status or "").split())
        key = _ALIASES.get(raw.lower())
        if key is None:
            key = "pending"
        if order.status != key:
            Order.objects.filter(pk=order.pk).update(status=key)


def backwards_noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("orders", "0011_normalize_refund_status_choices"),
    ]

    operations = [
        migrations.RunPython(
            forwards_normalize_order_status,
            backwards_noop,
        ),
    ]
