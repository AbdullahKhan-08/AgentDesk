"""Order.status is always stored as the choice key."""

from datetime import date
from io import BytesIO

from django.contrib.admin.sites import AdminSite
from django.contrib.auth.models import User
from django.test import RequestFactory, TestCase
from django.utils import timezone

from accounts.models import Company, UserProfile
from orders.admin import OrderAdmin
from orders.csv_import import import_company_csvs
from orders.models import Order, Product, normalize_order_status


def _csv(text: str) -> BytesIO:
    return BytesIO(text.encode("utf-8"))


class OrderStatusCanonicalTests(TestCase):
    def setUp(self):
        self.company = Company.objects.create(name="Status Canon Co")
        self.user = User.objects.create_user(
            username="status_canon_user",
            password="test-pass",
        )
        UserProfile.objects.create(
            user=self.user,
            company=self.company,
            role=UserProfile.ROLE_CUSTOMER,
        )
        self.product = Product.objects.create(
            company=self.company,
            name="Canon AC",
            category="AC",
            price="100.00",
            in_stock=True,
        )

    def test_normalize_order_status_keys_and_labels(self):
        self.assertEqual(normalize_order_status("delivered"), "delivered")
        self.assertEqual(normalize_order_status("DELIVERED"), "delivered")
        self.assertEqual(normalize_order_status("Delivered"), "delivered")
        self.assertEqual(normalize_order_status(" Pending "), "pending")
        self.assertIsNone(normalize_order_status("shipped"))

    def test_csv_import_status_case_variants_store_same_key(self):
        products = _csv(
            "name,category,price,in_stock,description\n"
            "Canon AC,AC,100.00,true,ok\n"
        )
        orders = _csv(
            "order_number,username,product_name,amount,status,order_date,"
            "tracking_number,carrier\n"
            "CAN-1,status_canon_user,Canon AC,100.00,delivered,"
            "2026-01-01,,\n"
            "CAN-2,status_canon_user,Canon AC,100.00,DELIVERED,"
            "2026-01-02,,\n"
            "CAN-3,status_canon_user,Canon AC,100.00,Delivered,"
            "2026-01-03,,\n"
        )
        result = import_company_csvs(
            company=self.company,
            products_file=products,
            orders_file=orders,
            products_name="products.csv",
            orders_name="orders.csv",
        )
        self.assertTrue(result.success, result.errors)
        for number in ("CAN-1", "CAN-2", "CAN-3"):
            order = Order.objects.get(
                company=self.company,
                order_number=number,
            )
            self.assertEqual(order.status, "delivered")
            self.assertEqual(order.get_status_display(), "Delivered")

    def test_admin_save_keeps_delivered_status(self):
        order = Order.objects.create(
            company=self.company,
            user=self.user,
            order_number="CAN-ADM",
            product=self.product,
            product_name=self.product.name,
            amount="100.00",
            status="delivered",
            created_at=timezone.now(),
            delivered_date=date(2026, 1, 10),
        )
        site = AdminSite()
        model_admin = OrderAdmin(Order, site)
        request = RequestFactory().post("/admin/orders/order/")
        request.user = User.objects.create_superuser(
            username="status_super",
            email="super@example.com",
            password="test-pass",
        )
        Form = model_admin.get_form(request, obj=order)
        form = Form(
            data={
                "company": self.company.pk,
                "user": self.user.pk,
                "order_number": order.order_number,
                "product": self.product.pk,
                "product_name": order.product_name,
                "amount": "100.00",
                "status": "delivered",
                "carrier": "",
                "tracking_number": "",
                "delivery": "",
                "delivered_date": "2026-01-15",
                "created_at_0": order.created_at.date().isoformat(),
                "created_at_1": order.created_at.time().strftime("%H:%M:%S"),
            },
            instance=order,
        )
        self.assertTrue(form.is_valid(), form.errors)
        saved = form.save()
        saved.refresh_from_db()
        self.assertEqual(saved.status, "delivered")
        self.assertEqual(saved.delivered_date, date(2026, 1, 15))
        # Dropdown initial value matches the stored key.
        bound = Form(instance=order)
        self.assertEqual(bound.initial.get("status"), "delivered")
