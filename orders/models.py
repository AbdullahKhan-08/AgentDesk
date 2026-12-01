from django.conf import settings
from django.db import models


class Product(models.Model):
    company = models.ForeignKey(
        "accounts.Company",
        on_delete=models.CASCADE,
        related_name="products",
    )
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    category = models.CharField(max_length=100)
    in_stock = models.BooleanField(default=True)

    def __str__(self):
        return self.name


def normalize_order_status(raw: str | None) -> str | None:
    """
    Map any case of key or label to the canonical choice key.
    Keys: pending, dispatched, delivered, cancelled.
    """
    text = " ".join(str(raw or "").split())
    if not text:
        return None
    aliases = {
        key.lower(): key
        for key, _label in Order.STATUS_CHOICES
    }
    aliases.update(
        {
            label.lower(): key
            for key, label in Order.STATUS_CHOICES
        }
    )
    return aliases.get(text.lower())


class Order(models.Model):
    # Stored values are lowercase keys; labels are Title Case for display.
    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("dispatched", "Dispatched"),
        ("delivered", "Delivered"),
        ("cancelled", "Cancelled"),
    ]

    company = models.ForeignKey(
        "accounts.Company",
        on_delete=models.CASCADE,
        related_name="orders",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="orders",
    )
    order_number = models.CharField(max_length=64)
    product = models.ForeignKey(
        Product,
        on_delete=models.SET_NULL,
        null=True,
        related_name="orders",
    )
    product_name = models.CharField(max_length=255)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    status = models.CharField(
        max_length=100,
        choices=STATUS_CHOICES,
        default="pending",
    )
    carrier = models.CharField(max_length=100, blank=True)
    tracking_number = models.CharField(max_length=100, blank=True)
    delivery = models.TextField(blank=True)
    delivered_date = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField()
    updated_at = models.DateTimeField(auto_now=True, null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["company", "order_number"],
                name="uniq_order_company_order_number",
            ),
        ]

    def save(self, *args, **kwargs):
        normalized = normalize_order_status(self.status)
        if normalized is not None:
            self.status = normalized
        super().save(*args, **kwargs)

    def __str__(self):
        return (
            f"Order {self.order_number} "
            f"(#{self.pk})-{self.product_name} ({self.status})"
        )


class RefundRequest(models.Model):
    # Canonical keys only: pending, approved, denied (labels Pending, …).
    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("approved", "Approved"),
        ("denied", "Denied"),
    ]
    company = models.ForeignKey(
        "accounts.Company",
        on_delete=models.CASCADE,
        related_name="refund_requests",
    )
    order = models.ForeignKey(
        Order,
        on_delete=models.CASCADE,
        related_name="refund_request",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="refund_requests",
    )
    reason = models.TextField()
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="pending",
    )
    customer_safe_reason = models.TextField(blank=True)
    internal_notes = models.TextField(blank=True)
    created_at = models.DateTimeField()
    decided_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return (
            f"Refund for Order {self.order.order_number} - {self.status}"
        )
