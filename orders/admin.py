from django.contrib import admin
from .models import Order, Product, RefundRequest
# Register your models here.


class ProductAdmin(admin.ModelAdmin):
    list_display = ['name', 'price', 'category', 'in_stock']


class OrderAdmin(admin.ModelAdmin):
    list_display = [
        'user',
        'product_name',
        'amount',
        'status',
        'carrier',
        'tracking_number',
        'delivered_date',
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
