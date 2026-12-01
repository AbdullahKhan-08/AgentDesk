"""Support agent must load this order's refund status before refund replies."""

from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone

from accounts.models import Company, UserProfile
from orders.models import Order, Product, RefundRequest
from support.agents import (
    format_this_order_refund_context,
    message_needs_refund_history,
    run_support_agent,
)
from support.models import AgentLog, Conversation, Message
from support.tests.test_agent_loop import _text_response
from support.tools import get_refund_history


class RefundStatusAwarenessTests(TestCase):
    def setUp(self):
        self.company = Company.objects.create(name="Refund Aware Co")
        self.user = User.objects.create_user(
            username="refund_aware_cust",
            password="test-pass",
            first_name="Sam",
        )
        UserProfile.objects.create(
            user=self.user,
            company=self.company,
            role=UserProfile.ROLE_CUSTOMER,
        )
        product = Product.objects.create(
            company=self.company,
            name="Aware AC",
            category="AC",
            price="200.00",
            in_stock=True,
        )
        self.order = Order.objects.create(
            company=self.company,
            user=self.user,
            order_number="ORD-5002",
            product=product,
            product_name=product.name,
            amount="200.00",
            status="delivered",
            created_at=timezone.now(),
        )
        self.conv = Conversation.objects.create(
            company=self.company,
            user=self.user,
            order=self.order,
        )

    def _ask_policy(self, reply_text: str = "Noted."):
        Message.objects.create(
            conversation=self.conv,
            role="user",
            content="What is the refund policy for this order?",
        )
        with patch("support.agents._llm_messages_create") as mock_llm:
            mock_llm.return_value = _text_response(reply_text)
            reply = run_support_agent(
                "What is the refund policy for this order?",
                self.conv.pk,
                self.order.pk,
                self.user.pk,
            )
            system_prompt = mock_llm.call_args.kwargs["system"]
        return reply, system_prompt

    def test_message_needs_refund_history_detects_policy(self):
        self.assertTrue(
            message_needs_refund_history(
                "What is the refund policy for this order?",
            ),
        )
        self.assertFalse(message_needs_refund_history("Thanks"))

    def test_approved_refund_injected_before_reply(self):
        RefundRequest.objects.create(
            company=self.company,
            order=self.order,
            user=self.user,
            reason="Item unused",
            status="approved",
            customer_safe_reason="Full refund approved for unused item.",
            created_at=timezone.now(),
            decided_at=timezone.now(),
        )
        reply, system_prompt = self._ask_policy(
            "Your refund is **Approved**. Full refund approved for unused item.",
        )
        self.assertIn("Approved", system_prompt)
        self.assertIn("Full refund approved for unused item.", system_prompt)
        self.assertIn("Do NOT offer to start a new refund request", system_prompt)
        self.assertTrue(
            AgentLog.objects.filter(
                conversation=self.conv,
                event_type="tool_call",
                message__icontains="get_refund_history",
            ).exists(),
        )
        self.assertIn("Approved", reply)

    def test_denied_refund_injected_before_reply(self):
        RefundRequest.objects.create(
            company=self.company,
            order=self.order,
            user=self.user,
            reason="Outside window",
            status="denied",
            customer_safe_reason="Denied because the return window closed.",
            created_at=timezone.now(),
            decided_at=timezone.now(),
        )
        _reply, system_prompt = self._ask_policy()
        self.assertIn("Denied", system_prompt)
        self.assertIn(
            "Denied because the return window closed.",
            system_prompt,
        )
        self.assertIn("Do NOT offer to start a new refund request", system_prompt)

    def test_pending_refund_says_company_team_will_look(self):
        RefundRequest.objects.create(
            company=self.company,
            order=self.order,
            user=self.user,
            reason="Waiting",
            status="pending",
            created_at=timezone.now(),
        )
        _reply, system_prompt = self._ask_policy()
        self.assertIn("Pending", system_prompt)
        self.assertIn(
            "company team will look at this Pending refund",
            system_prompt,
        )
        self.assertIn("Do NOT offer to start a new refund request", system_prompt)
        history = get_refund_history(self.conv)
        block = format_this_order_refund_context(history)
        self.assertIn("Pending", block)
        self.assertNotIn("Under Review", block)

    def test_no_refund_allows_policy_help(self):
        _reply, system_prompt = self._ask_policy()
        self.assertIn("No refund request exists yet", system_prompt)
        self.assertTrue(
            AgentLog.objects.filter(
                conversation=self.conv,
                event_type="tool_call",
                message__icontains="get_refund_history",
            ).exists(),
        )
        history = get_refund_history(self.conv)
        self.assertIsNone(history["this_order_refund"])
