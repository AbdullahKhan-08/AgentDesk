"""Customer-facing statuses never say Under Review."""

from django.contrib.auth.models import User
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import Company, UserProfile
from orders.models import Order, Product, RefundRequest
from orders.views import serialize_order_refunds
from support.agents import format_this_order_refund_context
from support.models import Conversation
from support.tools import get_refund_history, refund_status_label


class StatusWordingTests(TestCase):
    def setUp(self):
        self.company = Company.objects.create(name="Status Wording Co")
        self.admin = User.objects.create_user(
            username="status_admin",
            password="test-pass",
        )
        UserProfile.objects.create(
            user=self.admin,
            company=self.company,
            role=UserProfile.ROLE_COMPANY_ADMIN,
        )
        self.customer = User.objects.create_user(
            username="status_cust",
            password="test-pass",
            first_name="Pat",
        )
        UserProfile.objects.create(
            user=self.customer,
            company=self.company,
            role=UserProfile.ROLE_CUSTOMER,
        )
        product = Product.objects.create(
            company=self.company,
            name="Status AC",
            category="AC",
            price="100.00",
            in_stock=True,
        )
        self.order = Order.objects.create(
            company=self.company,
            user=self.customer,
            order_number="ST-1",
            product=product,
            product_name=product.name,
            amount="100.00",
            status="delivered",
            created_at=timezone.now(),
        )
        self.refund = RefundRequest.objects.create(
            company=self.company,
            order=self.order,
            user=self.customer,
            reason="Need help",
            status="pending",
            created_at=timezone.now(),
        )
        self.conv = Conversation.objects.create(
            company=self.company,
            user=self.customer,
            order=self.order,
        )

    def test_refund_status_label_never_under_review(self):
        self.assertEqual(refund_status_label("pending"), "Pending")
        self.assertEqual(refund_status_label("approved"), "Approved")
        self.assertEqual(refund_status_label("denied"), "Denied")
        self.assertEqual(refund_status_label("under_review"), "Pending")
        self.assertNotEqual(refund_status_label("under_review"), "Under Review")

    def test_handoff_context_shows_pending_not_under_review(self):
        history = get_refund_history(self.conv)
        block = format_this_order_refund_context(history)
        self.assertIn("Pending", block)
        self.assertNotIn("Under Review", block)
        self.assertNotIn("under review", block.lower())

    def test_dashboard_and_import_pages_omit_under_review(self):
        client = Client()
        client.force_login(self.admin)
        dash = client.get(reverse("dashboard"))
        self.assertEqual(dash.status_code, 200)
        html = dash.content.decode("utf-8")
        self.assertIn("Refund: Pending", html)
        self.assertIn("Order: Delivered", html)
        self.assertNotIn("Under Review", html)

        import_page = client.get(reverse("import_data"))
        self.assertEqual(import_page.status_code, 200)
        import_html = import_page.content.decode("utf-8")
        self.assertIn("Pending, Approved, Denied", import_html)
        self.assertNotIn("Under Review", import_html)

    def test_serialize_order_refunds_uses_canonical_labels(self):
        rows = serialize_order_refunds(self.order)
        self.assertEqual(rows[0]["status"], "pending")
        self.assertEqual(rows[0]["status_display"], "Pending")
        self.assertNotIn("Under Review", rows[0]["status_display"])
