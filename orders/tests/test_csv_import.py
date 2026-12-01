"""CSV import service tests for Company Admin."""

from io import BytesIO

from django.contrib.auth.models import User
from django.test import TestCase

from accounts.models import Company, UserProfile
from orders.csv_import import import_company_csvs
from orders.models import Order, Product, RefundRequest


def _csv(text: str) -> BytesIO:
    return BytesIO(text.encode("utf-8"))


class CsvImportServiceTests(TestCase):
    def setUp(self):
        self.company = Company.objects.create(name="Import Co One")
        self.other = Company.objects.create(name="Import Co Two")
        other_user = User.objects.create_user(
            username="other_co_user",
            password="x",
        )
        UserProfile.objects.create(
            user=other_user,
            company=self.other,
            role=UserProfile.ROLE_CUSTOMER,
        )

    def test_bad_middle_row_saves_nothing_and_names_row(self):
        products = _csv(
            "name,category,price,in_stock,description\n"
            "Good AC,AC,1000.00,true,ok\n"
            "Bad AC,AC,not-a-price,true,bad\n"
            "Also Good,AC,2000.00,yes,ok\n"
        )
        result = import_company_csvs(
            company=self.company,
            products_file=products,
            products_name="products.csv",
        )
        self.assertFalse(result.success)
        self.assertEqual(Product.objects.filter(company=self.company).count(), 0)
        self.assertTrue(result.errors)
        err = result.errors[0]
        self.assertEqual(err.file_name, "products.csv")
        self.assertEqual(err.row_number, 3)
        self.assertIn("price", err.problem.lower())

    def test_good_file_creates_orders_and_customers(self):
        products = _csv(
            "name,category,price,in_stock,description\n"
            "Import AC,AC,1500.00,true,Demo unit\n"
        )
        orders = _csv(
            "order_number,username,product_name,amount,status,order_date,"
            "tracking_number,carrier\n"
            "IMP-1,new_import_user,Import AC,1500.00,Pending,2026-02-01,,\n"
            "IMP-2,new_import_user,Missing Product,99.00,Delivered,"
            "2026-02-02 10:15,TRK1,FastShip\n"
        )
        result = import_company_csvs(
            company=self.company,
            products_file=products,
            orders_file=orders,
            products_name="products.csv",
            orders_name="orders.csv",
        )
        self.assertTrue(result.success, result.errors)
        self.assertEqual(result.products_created, 1)
        self.assertEqual(result.orders_created, 2)
        self.assertEqual(result.customers_created, 1)

        user = User.objects.get(username="new_import_user")
        self.assertFalse(user.has_usable_password())
        self.assertEqual(user.userprofile.company_id, self.company.pk)
        self.assertEqual(user.userprofile.role, UserProfile.ROLE_CUSTOMER)

        order1 = Order.objects.get(company=self.company, order_number="IMP-1")
        self.assertEqual(order1.product.name, "Import AC")
        order2 = Order.objects.get(company=self.company, order_number="IMP-2")
        self.assertIsNone(order2.product_id)
        self.assertEqual(order2.product_name, "Missing Product")

    def test_orders_optional_delivered_date_column(self):
        products = _csv(
            "name,category,price,in_stock,description\n"
            "Date AC,AC,100.00,true,ok\n"
        )
        orders = _csv(
            "order_number,username,product_name,amount,status,order_date,"
            "tracking_number,carrier,delivered_date\n"
            "DD-1,date_user,Date AC,100.00,Delivered,2026-02-01,"
            "TRK1,FastShip,2026-02-05\n"
            "DD-2,date_user,Date AC,100.00,Pending,2026-02-02,,,\n"
        )
        result = import_company_csvs(
            company=self.company,
            products_file=products,
            orders_file=orders,
            products_name="products.csv",
            orders_name="orders.csv",
        )
        self.assertTrue(result.success, result.errors)
        order1 = Order.objects.get(company=self.company, order_number="DD-1")
        self.assertEqual(str(order1.delivered_date), "2026-02-05")
        order2 = Order.objects.get(company=self.company, order_number="DD-2")
        self.assertIsNone(order2.delivered_date)

    def test_orders_invalid_delivered_date_is_row_error(self):
        products = _csv(
            "name,category,price,in_stock,description\n"
            "Bad Date AC,AC,100.00,true,ok\n"
        )
        orders = _csv(
            "order_number,username,product_name,amount,status,order_date,"
            "tracking_number,carrier,delivered_date\n"
            "BD-1,bad_date_user,Bad Date AC,100.00,Delivered,2026-02-01,"
            "TRK1,FastShip,02-05-2026\n"
        )
        result = import_company_csvs(
            company=self.company,
            products_file=products,
            orders_file=orders,
            products_name="products.csv",
            orders_name="orders.csv",
        )
        self.assertFalse(result.success)
        self.assertEqual(Order.objects.filter(company=self.company).count(), 0)
        self.assertIn("delivered_date", result.errors[0].problem.lower())

    def test_orders_missing_delivered_date_column_is_fine(self):
        products = _csv(
            "name,category,price,in_stock,description\n"
            "No Col AC,AC,100.00,true,ok\n"
        )
        orders = _csv(
            "order_number,username,product_name,amount,status,order_date,"
            "tracking_number,carrier\n"
            "NC-1,no_col_user,No Col AC,100.00,Delivered,2026-02-01,"
            "TRK1,FastShip\n"
        )
        result = import_company_csvs(
            company=self.company,
            products_file=products,
            orders_file=orders,
            products_name="products.csv",
            orders_name="orders.csv",
        )
        self.assertTrue(result.success, result.errors)
        order = Order.objects.get(company=self.company, order_number="NC-1")
        self.assertIsNone(order.delivered_date)

    def test_username_from_other_company_is_row_error(self):
        orders = _csv(
            "order_number,username,product_name,amount,status,order_date,"
            "tracking_number,carrier\n"
            "IMP-9,other_co_user,Any Product,10.00,Pending,2026-03-01,,\n"
        )
        result = import_company_csvs(
            company=self.company,
            orders_file=orders,
            orders_name="orders.csv",
        )
        self.assertFalse(result.success)
        self.assertEqual(Order.objects.filter(company=self.company).count(), 0)
        self.assertTrue(result.errors)
        err = result.errors[0]
        self.assertEqual(err.file_name, "orders.csv")
        self.assertEqual(err.row_number, 2)
        self.assertIn("another company", err.problem.lower())

    def test_refund_username_must_match_order_customer(self):
        Product.objects.create(
            company=self.company,
            name="Refund AC",
            category="AC",
            price="100.00",
            in_stock=True,
        )
        customer = User.objects.create_user(username="refund_owner", password="x")
        UserProfile.objects.create(
            user=customer,
            company=self.company,
            role=UserProfile.ROLE_CUSTOMER,
        )
        from django.utils import timezone

        Order.objects.create(
            company=self.company,
            user=customer,
            order_number="REF-1",
            product_name="Refund AC",
            amount="100.00",
            status="delivered",
            created_at=timezone.now(),
        )
        refunds = _csv(
            "order_number,username,reason,status,decision_reason\n"
            "REF-1,someone_else,Want refund,Pending,\n"
        )
        result = import_company_csvs(
            company=self.company,
            refunds_file=refunds,
            refunds_name="refunds.csv",
        )
        self.assertFalse(result.success)
        self.assertEqual(
            RefundRequest.objects.filter(company=self.company).count(),
            0,
        )
        self.assertIn("does not match", result.errors[0].problem.lower())
