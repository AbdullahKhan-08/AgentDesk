"""Customer-facing pages show order_number, not internal pk."""

from django.contrib.auth.models import User
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import Company, UserProfile
from orders.models import Order, Product


class OrderNumberDisplayTests(TestCase):
    def setUp(self):
        self.company = Company.objects.create(name="Display Co")
        self.user = User.objects.create_user(
            username="display_customer",
            password="test-pass",
            first_name="Dana",
        )
        UserProfile.objects.create(
            user=self.user,
            company=self.company,
            role=UserProfile.ROLE_CUSTOMER,
        )
        product = Product.objects.create(
            company=self.company,
            name="Display AC",
            category="AC",
            price="1000.00",
            in_stock=True,
        )
        self.order = Order.objects.create(
            company=self.company,
            user=self.user,
            order_number="ORD-5001",
            product=product,
            product_name=product.name,
            amount=product.price,
            status="pending",
            created_at=timezone.now(),
        )
        self.client = Client()
        self.client.force_login(self.user)

    def test_orders_list_shows_order_number_not_pk(self):
        response = self.client.get(reverse("orders_list"))
        self.assertEqual(response.status_code, 200)
        html = response.content.decode("utf-8")
        self.assertIn(f"Order {self.order.order_number}", html)
        self.assertNotIn(f"Order #{self.order.pk}", html)

    def test_order_detail_shows_order_number_not_pk(self):
        response = self.client.get(
            reverse("order_detail", args=[self.order.pk]),
        )
        self.assertEqual(response.status_code, 200)
        html = response.content.decode("utf-8")
        self.assertIn(f"Order {self.order.order_number}", html)
        self.assertNotIn(f"Order #{self.order.pk}", html)
        # URL still uses internal pk.
        self.assertIn(f"/support/chat/{self.order.pk}/", html)
