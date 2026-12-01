"""Customer orders, policies, chat isolation and chat rule tests."""

from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.files.base import ContentFile
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import Company, UserProfile
from orders.models import Order, Product, RefundRequest
from support.models import Conversation, PolicyDocument
from support.tests.chroma_test_case import ChromaIsolatedTestCase


class CustomerPagesIsolationTests(ChromaIsolatedTestCase):
    def setUp(self):
        self.co1 = Company.objects.create(name="Cust Page Co One")
        self.co2 = Company.objects.create(name="Cust Page Co Two")
        self.cust1 = User.objects.create_user(
            username="cust_page_1",
            password="test-pass",
            first_name="Ali",
        )
        self.cust2 = User.objects.create_user(
            username="cust_page_2",
            password="test-pass",
            first_name="Sara",
        )
        UserProfile.objects.create(
            user=self.cust1,
            company=self.co1,
            role=UserProfile.ROLE_CUSTOMER,
        )
        UserProfile.objects.create(
            user=self.cust2,
            company=self.co2,
            role=UserProfile.ROLE_CUSTOMER,
        )
        p1 = Product.objects.create(
            company=self.co1,
            name="Cust AC 1",
            category="AC",
            price="100.00",
            in_stock=True,
        )
        p2 = Product.objects.create(
            company=self.co2,
            name="Cust AC 2",
            category="AC",
            price="100.00",
            in_stock=True,
        )
        self.order1 = Order.objects.create(
            company=self.co1,
            user=self.cust1,
            order_number="CP-1",
            product=p1,
            product_name=p1.name,
            amount="100.00",
            status="dispatched",
            carrier="TCS",
            tracking_number="TRK-1",
            created_at=timezone.now(),
        )
        self.order2 = Order.objects.create(
            company=self.co2,
            user=self.cust2,
            order_number="CP-2",
            product=p2,
            product_name=p2.name,
            amount="100.00",
            status="pending",
            created_at=timezone.now(),
        )
        self.doc1 = PolicyDocument(
            company=self.co1,
            doc_type=PolicyDocument.DOC_TYPE_REFUND,
            title="Co One Refund Policy",
            file_hash="cust_policy_hash_1",
            chunk_count=1,
        )
        self.doc1.file.save(
            "refund_co1.pdf",
            ContentFile(b"%PDF-1.4 co1"),
            save=False,
        )
        self.doc1.save()
        self.doc2 = PolicyDocument(
            company=self.co2,
            doc_type=PolicyDocument.DOC_TYPE_WARRANTY,
            title="Co Two Warranty Policy",
            file_hash="cust_policy_hash_2",
            chunk_count=1,
        )
        self.doc2.file.save(
            "warranty_co2.pdf",
            ContentFile(b"%PDF-1.4 co2"),
            save=False,
        )
        self.doc2.save()
        self.client = Client()

    def test_customer_sees_only_own_orders(self):
        self.client.force_login(self.cust1)
        response = self.client.get(reverse("orders_list"))
        html = response.content.decode("utf-8")
        self.assertEqual(response.status_code, 200)
        self.assertIn("CP-1", html)
        self.assertNotIn("CP-2", html)

    def test_empty_orders_message(self):
        empty_co = Company.objects.create(name="Empty Orders Co")
        user = User.objects.create_user(
            username="empty_orders_cust",
            password="test-pass",
        )
        UserProfile.objects.create(
            user=user,
            company=empty_co,
            role=UserProfile.ROLE_CUSTOMER,
        )
        self.client.force_login(user)
        response = self.client.get(reverse("orders_list"))
        html = response.content.decode("utf-8")
        self.assertIn("You have no orders yet", html)
        self.assertNotIn("Get Help", html)
        self.assertNotIn("Support Agent", html)

    def test_other_company_order_id_returns_404(self):
        self.client.force_login(self.cust1)
        response = self.client.get(
            reverse("order_detail", args=[self.order2.pk]),
        )
        self.assertEqual(response.status_code, 404)

    def test_order_detail_shows_status_tracking_carrier_refund(self):
        RefundRequest.objects.create(
            company=self.co1,
            order=self.order1,
            user=self.cust1,
            reason="Too late",
            status="pending",
            created_at=timezone.now(),
        )
        self.client.force_login(self.cust1)
        response = self.client.get(
            reverse("order_detail", args=[self.order1.pk]),
        )
        html = response.content.decode("utf-8")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Dispatched", html)
        self.assertIn("TCS", html)
        self.assertIn("TRK-1", html)
        self.assertIn("Order status", html)
        self.assertIn("Refund status", html)
        self.assertIn("Pending", html)
        self.assertNotIn("Under Review", html)

    def test_customer_policies_only_own_company(self):
        self.client.force_login(self.cust1)
        response = self.client.get(reverse("customer_policies"))
        html = response.content.decode("utf-8")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Co One Refund Policy", html)
        self.assertIn("Refund", html)
        self.assertNotIn("Co Two Warranty Policy", html)

    def test_other_company_policy_file_returns_404(self):
        self.client.force_login(self.cust1)
        response = self.client.get(
            reverse("customer_policy_file", args=[self.doc2.pk]),
        )
        self.assertEqual(response.status_code, 404)


class CustomerChatRulesTests(TestCase):
    def setUp(self):
        self.company = Company.objects.create(name="Chat Rules Co")
        self.user = User.objects.create_user(
            username="chat_rules_cust",
            password="test-pass",
        )
        UserProfile.objects.create(
            user=self.user,
            company=self.company,
            role=UserProfile.ROLE_CUSTOMER,
        )
        product = Product.objects.create(
            company=self.company,
            name="Chat AC",
            category="AC",
            price="100.00",
            in_stock=True,
        )
        self.order = Order.objects.create(
            company=self.company,
            user=self.user,
            order_number="CHAT-1",
            product=product,
            product_name=product.name,
            amount="100.00",
            status="pending",
            created_at=timezone.now(),
        )
        self.client = Client()
        self.client.force_login(self.user)
        self.chat_url = reverse("chat", args=[self.order.pk])

    def test_empty_message_rejected(self):
        response = self.client.post(
            self.chat_url,
            data='{"message": "   "}',
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("Empty message", response.json()["error"])

    def test_message_over_1000_chars_rejected(self):
        response = self.client.post(
            self.chat_url,
            data=('{"message": "' + ("x" * 1001) + '"}'),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("too long", response.json()["error"])

    @patch("support.views.run_support_agent", return_value="Hello back")
    def test_conversation_continues_on_reopen(self, _mock_agent):
        first = self.client.post(
            self.chat_url,
            data='{"message": "Hi there"}',
            content_type="application/json",
        )
        self.assertEqual(first.status_code, 200)
        conv = Conversation.objects.get(user=self.user, order=self.order)
        self.assertEqual(conv.messages.count(), 2)

        second = self.client.post(
            self.chat_url,
            data='{"message": "Still here"}',
            content_type="application/json",
        )
        self.assertEqual(second.status_code, 200)
        self.assertEqual(
            Conversation.objects.filter(
                user=self.user,
                order=self.order,
            ).count(),
            1,
        )
        self.assertEqual(conv.messages.count(), 4)

        detail = self.client.get(
            reverse("order_detail", args=[self.order.pk]),
        )
        html = detail.content.decode("utf-8")
        self.assertIn("Hi there", html)
        self.assertIn("Hello back", html)
        self.assertIn("Still here", html)

    @patch("support.views.run_support_agent", return_value="ok")
    def test_rate_limit_ten_messages_per_minute(self, _mock_agent):
        for i in range(10):
            response = self.client.post(
                self.chat_url,
                data=f'{{"message": "msg {i}"}}',
                content_type="application/json",
            )
            self.assertEqual(response.status_code, 200, msg=f"msg {i}")

        blocked = self.client.post(
            self.chat_url,
            data='{"message": "one too many"}',
            content_type="application/json",
        )
        self.assertEqual(blocked.status_code, 429)
        self.assertIn("10 messages per minute", blocked.json()["error"])

    def test_chat_other_customer_order_returns_404(self):
        other = User.objects.create_user(
            username="chat_other_cust",
            password="test-pass",
        )
        UserProfile.objects.create(
            user=other,
            company=self.company,
            role=UserProfile.ROLE_CUSTOMER,
        )
        product = Product.objects.get(company=self.company)
        other_order = Order.objects.create(
            company=self.company,
            user=other,
            order_number="CHAT-OTHER",
            product=product,
            product_name=product.name,
            amount="100.00",
            status="pending",
            created_at=timezone.now(),
        )
        response = self.client.post(
            reverse("chat", args=[other_order.pk]),
            data='{"message": "hello"}',
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 404)
