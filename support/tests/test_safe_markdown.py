"""Safe markdown rendering and XSS escape tests."""

from django.contrib.auth.models import User
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import Company, UserProfile
from orders.models import Order, Product
from support.models import AgentLog, Conversation, Message
from support.safe_markdown import render_safe_markdown


class SafeMarkdownUnitTests(TestCase):
    def test_escapes_script_tags(self):
        html_out = render_safe_markdown('<script>alert(1)</script>')
        self.assertNotIn("<script>", html_out)
        self.assertIn("&lt;script&gt;", html_out)

    def test_bold_and_bullets(self):
        html_out = render_safe_markdown(
            "Hello **world**\n- first item\n- second item",
        )
        self.assertIn("<strong>world</strong>", html_out)
        self.assertIn("<li>first item</li>", html_out)
        self.assertIn("<li>second item</li>", html_out)


class SafeMarkdownViewTests(TestCase):
    def setUp(self):
        self.company = Company.objects.create(name="Markdown Escape Co")
        self.admin = User.objects.create_user(
            username="md_escape_admin",
            password="test-pass",
        )
        UserProfile.objects.create(
            user=self.admin,
            company=self.company,
            role=UserProfile.ROLE_COMPANY_ADMIN,
        )
        self.customer = User.objects.create_user(
            username="md_escape_customer",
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
            name="MD AC",
            category="AC",
            price="100.00",
            in_stock=True,
        )
        order = Order.objects.create(
            company=self.company,
            user=self.customer,
            order_number="MD-1",
            product=product,
            product_name=product.name,
            amount="100.00",
            status="pending",
            created_at=timezone.now(),
        )
        self.conversation = Conversation.objects.create(
            company=self.company,
            user=self.customer,
            order=order,
        )
        Message.objects.create(
            conversation=self.conversation,
            role="agent",
            content=(
                "Please read this carefully: <script>alert('xss')</script>\n"
                "**Important**\n"
                "- step one"
            ),
        )
        AgentLog.objects.create(
            conversation=self.conversation,
            event_type="final",
            message="<script>alert('log')</script> **done**",
        )

    def test_conversation_detail_escapes_script_in_reply(self):
        client = Client()
        client.force_login(self.admin)
        response = client.get(
            reverse("conversation_detail", args=[self.conversation.pk]),
        )
        self.assertEqual(response.status_code, 200)
        html = response.content.decode("utf-8")
        self.assertNotIn("<script>alert('xss')</script>", html)
        self.assertNotIn("<script>alert('log')</script>", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertIn("<strong>Important</strong>", html)
        self.assertIn("<li>step one</li>", html)
        self.assertIn("<strong>done</strong>", html)

    def test_order_detail_escapes_script_in_reply(self):
        client = Client()
        client.force_login(self.customer)
        response = client.get(
            reverse("order_detail", args=[self.conversation.order_id]),
        )
        self.assertEqual(response.status_code, 200)
        html = response.content.decode("utf-8")
        self.assertNotIn("<script>alert('xss')</script>", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertIn("<strong>Important</strong>", html)
