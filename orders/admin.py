from django.contrib import admin
from .models import Order, Product, RefundRequest
# Register your models here.


class ProductAdmin(admin.ModelAdmin):
    list_display = ['name', 'price', 'category', 'in_stock']


class OrderAdmin(admin.ModelAdmin):
    list_display = [
        "order_number",
        "user",
        "product_name",
        "amount",
        "status",
        "carrier",
        "tracking_number",
        "delivered_date",
    ]
    list_filter = ["status"]
    # Explicit fields so the status dropdown uses STATUS_CHOICES keys.
    fields = [
        "company",
        "user",
        "order_number",
        "product",
        "product_name",
        "amount",
        "status",
        "carrier",
        "tracking_number",
        "delivery",
        "delivered_date",
        "created_at",
    ]


class RefundRequestAdmin(admin.ModelAdmin):
    list_display = [
        'order',
        'user',
        'reason',
        'status',
        'created_at',
        'decided_at',
    ]
    list_filter = ['status']
    readonly_fields = ['customer_safe_reason', 'internal_notes', 'decided_at']


admin.site.register(Product, ProductAdmin)
admin.site.register(Order, OrderAdmin)
admin.site.register(RefundRequest, RefundRequestAdmin)
