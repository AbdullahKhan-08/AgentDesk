"""Company-scoped dashboard and analytics tests."""

from django.contrib.auth.models import User
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import Company, UserProfile
from orders.models import Order, Product
from support.analytics import compute_company_analytics
from support.event_queue import (
    company_subscribers,
    publish,
    subscribe_company,
    unsubscribe_company,
)
from support.models import AgentLog, Conversation


class CompanyDashboardIsolationTests(TestCase):
    def setUp(self):
        self.co1 = Company.objects.create(name="Dash Co One")
        self.co2 = Company.objects.create(name="Dash Co Two")
        self.admin1 = User.objects.create_user(
            username="dash_admin_1",
            password="test-pass",
        )
        self.admin2 = User.objects.create_user(
            username="dash_admin_2",
            password="test-pass",
        )
        UserProfile.objects.create(
            user=self.admin1,
            company=self.co1,
            role=UserProfile.ROLE_COMPANY_ADMIN,
        )
        UserProfile.objects.create(
            user=self.admin2,
            company=self.co2,
            role=UserProfile.ROLE_COMPANY_ADMIN,
        )
        cust1 = User.objects.create_user(username="dash_cust_1", password="x")
        cust2 = User.objects.create_user(username="dash_cust_2", password="x")
        UserProfile.objects.create(
            user=cust1,
            company=self.co1,
            role=UserProfile.ROLE_CUSTOMER,
        )
        UserProfile.objects.create(
            user=cust2,
            company=self.co2,
            role=UserProfile.ROLE_CUSTOMER,
        )
        p1 = Product.objects.create(
            company=self.co1,
            name="Dash AC 1",
            category="AC",
            price="100.00",
            in_stock=True,
        )
        p2 = Product.objects.create(
            company=self.co2,
            name="Dash AC 2",
            category="AC",
            price="100.00",
            in_stock=True,
        )
        o1 = Order.objects.create(
            company=self.co1,
            user=cust1,
            order_number="DASH-1",
            product=p1,
            product_name=p1.name,
            amount="100.00",
            status="pending",
            created_at=timezone.now(),
        )
        o2 = Order.objects.create(
            company=self.co2,
            user=cust2,
            order_number="DASH-2",
            product=p2,
            product_name=p2.name,
            amount="100.00",
            status="pending",
            created_at=timezone.now(),
        )
        self.conv1 = Conversation.objects.create(
            company=self.co1,
            user=cust1,
            order=o1,
        )
        self.conv2 = Conversation.objects.create(
            company=self.co2,
            user=cust2,
            order=o2,
        )
        AgentLog.objects.create(
            conversation=self.conv1,
            event_type="human_handoff",
            message="needs review",
        )

    def test_each_admin_sees_only_own_company_conversations(self):
        client = Client()
        client.force_login(self.admin1)
        response = client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, 200)
        html = response.content.decode("utf-8")
        self.assertIn("DASH-1", html)
        self.assertNotIn("DASH-2", html)
        self.assertIn("Needs attention", html)

        client.force_login(self.admin2)
        response = client.get(reverse("dashboard"))
        html = response.content.decode("utf-8")
        self.assertIn("DASH-2", html)
        self.assertNotIn("DASH-1", html)

    def test_opening_other_company_conversation_returns_404(self):
        client = Client()
        client.force_login(self.admin1)
        response = client.get(
            reverse("conversation_detail", args=[self.conv2.pk]),
        )
        self.assertEqual(response.status_code, 404)

    def test_company_sse_publish_is_isolated(self):
        q1 = subscribe_company(self.co1.pk)
        q2 = subscribe_company(self.co2.pk)
        try:
            publish(
                self.conv1.pk,
                {"type": "final", "message": "hello co1"},
                company_id=self.co1.pk,
            )
            event1 = q1.get(timeout=1)
            self.assertEqual(event1["message"], "hello co1")
            self.assertTrue(q2.empty())
        finally:
            unsubscribe_company(self.co1.pk, q1)
            unsubscribe_company(self.co2.pk, q2)
            company_subscribers.clear()

    def test_analytics_empty_state(self):
        empty_co = Company.objects.create(name="Empty Analytics Co")
        admin = User.objects.create_user(
            username="empty_analytics_admin",
            password="test-pass",
        )
        UserProfile.objects.create(
            user=admin,
            company=empty_co,
            role=UserProfile.ROLE_COMPANY_ADMIN,
        )
        client = Client()
        client.force_login(admin)
        response = client.get(reverse("analytics"))
        self.assertEqual(response.status_code, 200)
        self.assertIn("not enough data yet", response.content.decode("utf-8"))

    def test_handoff_conversation_is_not_resolved(self):
        """A Human Handoff conversation is not counted as resolved."""
        cust = User.objects.get(username="dash_cust_1")
        product = Product.objects.get(company=self.co1, name="Dash AC 1")
        resolved_order = Order.objects.create(
            company=self.co1,
            user=cust,
            order_number="DASH-RESOLVED",
            product=product,
            product_name=product.name,
            amount="100.00",
            status="pending",
            created_at=timezone.now(),
        )
        Conversation.objects.create(
            company=self.co1,
            user=cust,
            order=resolved_order,
        )
        # conv1 already has a human_handoff log from setUp.
        stats = compute_company_analytics(self.co1)
        self.assertEqual(stats.total_conversations, 2)
        self.assertEqual(stats.needs_attention_count, 1)
        self.assertEqual(stats.resolved_conversations, 1)
        self.assertEqual(stats.resolution_rate, 50.0)

        client = Client()
        client.force_login(self.admin1)
        response = client.get(reverse("analytics"))
        html = response.content.decode("utf-8")
        self.assertEqual(response.status_code, 200)
        self.assertIn("50.0%", html)
        self.assertIn("without Manager Agent", html)
        self.assertIn("without a Human Handoff", html)
        self.assertIn("Needs attention", html)
        self.assertNotIn("Under review", html)
        self.assertIn("Not rated", html)
        self.assertNotIn("Unparsed", html)

    def test_greeting_uses_username_when_no_first_name(self):
        client = Client()
        customer = User.objects.get(username="dash_cust_1")
        customer.first_name = ""
        customer.save(update_fields=["first_name"])
        client.force_login(customer)
        response = client.get(
            reverse("order_detail", args=[self.conv1.order_id]),
        )
        html = response.content.decode("utf-8")
        self.assertIn(
            "Hi dash_cust_1, I'm Support Assistant from",
            html,
        )
