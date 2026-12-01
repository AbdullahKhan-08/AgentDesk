"""Human handoff only when needed; ignore meaningless text."""

from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone

from accounts.models import Company, UserProfile
from orders.models import Order, Product
from support.models import AgentLog, Conversation, Message
from support.tools import (
    HANDOFF_CONFIRMATION,
    HANDOFF_NOT_NEEDED,
    handoff_is_allowed,
    is_meaningless_or_offtopic_message,
    request_human_handoff,
)


class HandoffGateTests(TestCase):
    def setUp(self):
        self.company = Company.objects.create(name="Handoff Gate Co")
        self.user = User.objects.create_user(
            username="handoff_gate_cust",
            password="test-pass",
        )
        UserProfile.objects.create(
            user=self.user,
            company=self.company,
            role=UserProfile.ROLE_CUSTOMER,
        )
        product = Product.objects.create(
            company=self.company,
            name="Gate AC",
            category="AC",
            price="100.00",
            in_stock=True,
        )
        self.order = Order.objects.create(
            company=self.company,
            user=self.user,
            order_number="HG-1",
            product=product,
            product_name=product.name,
            amount="100.00",
            status="pending",
            created_at=timezone.now(),
        )
        self.conv = Conversation.objects.create(
            company=self.company,
            user=self.user,
            order=self.order,
        )

    def _user_msg(self, text: str) -> None:
        Message.objects.create(
            conversation=self.conv,
            role="user",
            content=text,
        )

    def test_lorem_ipsum_does_not_create_handoff(self):
        self._user_msg(
            "Lorem ipsum dolor sit amet, consectetur adipiscing elit, "
            "sed do eiusmod tempor incididunt ut labore."
        )
        self.assertTrue(
            is_meaningless_or_offtopic_message(
                "Lorem ipsum dolor sit amet consectetur",
            ),
        )
        result = request_human_handoff(
            "Documents do not cover this question.",
            conversation=self.conv,
        )
        self.assertEqual(result, HANDOFF_NOT_NEEDED)
        self.assertFalse(
            AgentLog.objects.filter(
                conversation=self.conv,
                event_type="human_handoff",
            ).exists(),
        )

    def test_offtopic_weather_does_not_create_handoff(self):
        self._user_msg("What is the weather in Karachi today?")
        result = request_human_handoff(
            "Nothing found in knowledge base.",
            conversation=self.conv,
        )
        self.assertEqual(result, HANDOFF_NOT_NEEDED)

    def test_customer_asks_for_human_creates_handoff(self):
        self._user_msg("Please let me talk to a human agent.")
        result = request_human_handoff(
            "Customer asked for a human.",
            conversation=self.conv,
        )
        self.assertEqual(result, HANDOFF_CONFIRMATION)
        self.assertTrue(
            AgentLog.objects.filter(
                conversation=self.conv,
                event_type="human_handoff",
            ).exists(),
        )

    def test_docs_gap_with_order_help_creates_handoff(self):
        self._user_msg("What is the refund policy for this order?")
        self.assertTrue(
            handoff_is_allowed(
                "Documents do not cover the refund question.",
                self.conv,
            ),
        )
        result = request_human_handoff(
            "Documents do not cover the refund question.",
            conversation=self.conv,
        )
        self.assertEqual(result, HANDOFF_CONFIRMATION)

    def test_abuse_more_than_twice_creates_handoff(self):
        self._user_msg("You are useless")
        self._user_msg("This is stupid")
        self._user_msg("You idiot stop this scam")
        result = request_human_handoff(
            "Customer was abusive more than twice.",
            conversation=self.conv,
        )
        self.assertEqual(result, HANDOFF_CONFIRMATION)
