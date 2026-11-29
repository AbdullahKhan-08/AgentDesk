from django.db import models
# for importing user model
from django.contrib.auth.models import User
# Create your models here.

class Product(models.Model):
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    price = models.DecimalField(max_digits=10,decimal_places=2)
    category = models.CharField(max_length = 100)
    in_stock = models.BooleanField(default=True) 
    
    def __str__(self):
        return self.name

class Order(models.Model):
    # status list for choices
    STATUS_CHOICES = [
        ("pending","Pending"),
        ("dispatched","Dispatched"),
        ("delivered","Delivered"),
        ("cancelled","Cancelled"),
    ]
    
    # we use cascade here becuase when the user deleted the orders agaisnt the user is also deleted.
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='orders')
    # SET_NULL is used because when product deleted the thing become null.
    product = models.ForeignKey(Product,on_delete=models.SET_NULL, null=True,related_name='orders')
    # The product_name field is used to display name of the prodcut even after delete that product to reflect the association with that order.
    product_name = models.CharField(max_length=255)
    amount = models.DecimalField(max_digits=10,decimal_places=2)
    status = models.CharField(max_length=100,choices=STATUS_CHOICES, default="pending")
    # Courier company
    carrier = models.CharField(max_length=100, blank=True)
    tracking_number = models.CharField(max_length=100,blank=True)
    delivery = models.TextField(blank=True)
    created_at = models.DateTimeField()
    updated_at = models.DateTimeField(auto_now=True,null=True)
    
    def __str__(self):
        return f"Order #{self.pk}-{self.product_name} ({self.status})"
    
class RefundRequest(models.Model):
    # we have used the first word with small letters and second first letter with capital letter
    #  it will return as html status option
    #  the 1st one goes to value attribute the second one goes inside the label
    STATUS_CHOICES = [
            ("pending", "Pending"),
            ("under_review", "Under Review"),
            ("approved", "Approved"),
            ("denied", "Denied"),
        ]
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="refund_request")
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="refund_requests")
    reason = models.TextField()
    # Html templates use this status to display status. get_status_display(), takes label, if name is order_display then the function will be get_order_status_dispaly().
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    customer_safe_reason = models.TextField(blank=True)
    internal_notes = models.TextField(blank=True)
    created_at = models.DateTimeField()
    decided_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        # "#" is working as a number means "Order Number"
        return f"Refund for Order #{self.order.id} - {self.status}"