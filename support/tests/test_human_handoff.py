"""request_human_handoff tool isolation and idempotency tests."""

import re

from django.contrib.auth.models import User
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import Company, UserProfile
from orders.models import Order, Product
from support.event_queue import (
    company_subscribers,
    subscribe_company,
    unsubscribe_company,
)
from support.models import AgentLog, Conversation
from support.tools import (
    HANDOFF_ALREADY,
    HANDOFF_CONFIRMATION,
    request_human_handoff,
)


def _attention_cells(html: str) -> list[str]:
    return re.findall(
        r'<td class="attention-cell">\s*(.*?)\s*</td>',
        html,
        flags=re.DOTALL,
    )


class RequestHumanHandoffTests(TestCase):
    def setUp(self):
        self.co1 = Company.objects.create(name="Handoff Co One")
        self.co2 = Company.objects.create(name="Handoff Co Two")
        self.admin1 = User.objects.create_user(
            username="handoff_admin_1",
            password="test-pass",
        )
        self.admin2 = User.objects.create_user(
            username="handoff_admin_2",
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
        cust1 = User.objects.create_user(
            username="handoff_cust_1",
            password="x",
        )
        cust2 = User.objects.create_user(
            username="handoff_cust_2",
            password="x",
        )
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
            name="Handoff AC 1",
            category="AC",
            price="100.00",
            in_stock=True,
        )
        p2 = Product.objects.create(
            company=self.co2,
            name="Handoff AC 2",
            category="AC",
            price="100.00",
            in_stock=True,
        )
        o1 = Order.objects.create(
            company=self.co1,
            user=cust1,
            order_number="HO-1",
            product=p1,
            product_name=p1.name,
            amount="100.00",
            status="pending",
            created_at=timezone.now(),
        )
        o2 = Order.objects.create(
            company=self.co2,
            user=cust2,
            order_number="HO-2",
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

    def test_logs_human_handoff_once_for_conversation(self):
        q1 = subscribe_company(self.co1.pk)
        q2 = subscribe_company(self.co2.pk)
        try:
            first = request_human_handoff(
                "Customer asked for a human agent",
                conversation=self.conv1,
            )
            self.assertEqual(first, HANDOFF_CONFIRMATION)
            self.assertEqual(
                AgentLog.objects.filter(
                    conversation=self.conv1,
                    event_type="human_handoff",
                ).count(),
                1,
            )
            self.assertTrue(self.conv1.needs_attention)

            event = q1.get(timeout=1)
            self.assertEqual(event["type"], "human_handoff")
            self.assertEqual(event["conversation_id"], self.conv1.pk)
            self.assertTrue(q2.empty())

            second = request_human_handoff(
                "Asked again for a manager",
                conversation=self.conv1,
            )
            self.assertEqual(second, HANDOFF_ALREADY)
            self.assertEqual(
                AgentLog.objects.filter(
                    conversation=self.conv1,
                    event_type="human_handoff",
                ).count(),
                1,
            )
            self.assertTrue(q2.empty())
        finally:
            unsubscribe_company(self.co1.pk, q1)
            unsubscribe_company(self.co2.pk, q2)
            company_subscribers.clear()

    def test_other_company_dashboard_does_not_show_handoff(self):
        request_human_handoff(
            "Needs company team review",
            conversation=self.conv1,
        )

        client = Client()
        client.force_login(self.admin1)
        response = client.get(reverse("dashboard"))
        html = response.content.decode("utf-8")
        self.assertIn("HO-1", html)
        self.assertNotIn("HO-2", html)
        cells = _attention_cells(html)
        self.assertTrue(cells)
        self.assertTrue(
            any("Needs attention" in cell for cell in cells),
        )

        client.force_login(self.admin2)
        response = client.get(reverse("dashboard"))
        html = response.content.decode("utf-8")
        self.assertIn("HO-2", html)
        self.assertNotIn("HO-1", html)
        cells = _attention_cells(html)
        self.assertTrue(cells)
        self.assertTrue(
            all("Needs attention" not in cell for cell in cells),
        )
        self.assertFalse(self.conv2.needs_attention)

    def test_reason_is_truncated_to_200_chars(self):
        prefix = "Customer asked for a human agent. "
        long_reason = prefix + ("x" * 250)
        result = request_human_handoff(
            long_reason,
            conversation=self.conv1,
        )
        self.assertEqual(result, HANDOFF_CONFIRMATION)
        log = AgentLog.objects.get(
            conversation=self.conv1,
            event_type="human_handoff",
        )
        # "Human Handoff: " + 200 chars
        self.assertEqual(len(log.message), len("Human Handoff: ") + 200)
