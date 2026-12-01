"""Part A: support agent loop limits and error handling."""

from types import SimpleNamespace
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone

from accounts.models import Company, UserProfile
from orders.models import Order, Product
from support.agents import FALLBACK_REPLY, MAX_TOOL_STEPS, run_support_agent
from support.models import AgentLog, Conversation, Message


def _text_response(text: str, stop_reason: str = "end_turn"):
    block = SimpleNamespace(type="text", text=text)
    return SimpleNamespace(stop_reason=stop_reason, content=[block])


def _tool_response(name: str, tool_input: dict, tool_id: str = "tool_1"):
    block = SimpleNamespace(
        type="tool_use",
        name=name,
        input=tool_input,
        id=tool_id,
    )
    return SimpleNamespace(stop_reason="tool_use", content=[block])


class SupportAgentLoopTests(TestCase):
    def setUp(self):
        self.company = Company.objects.create(name="Loop Test Co")
        self.user = User.objects.create_user(
            username="loop_customer",
            password="test-pass",
            first_name="Loop",
        )
        UserProfile.objects.create(
            user=self.user,
            company=self.company,
            role=UserProfile.ROLE_CUSTOMER,
        )
        product = Product.objects.create(
            company=self.company,
            name="Loop AC",
            category="AC",
            price="100.00",
            in_stock=True,
        )
        self.order = Order.objects.create(
            company=self.company,
            user=self.user,
            order_number="LOOP-1",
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
        Message.objects.create(
            conversation=self.conv,
            role="user",
            content="Hello",
        )

    def _run(self):
        return run_support_agent(
            "Hello",
            self.conv.pk,
            self.order.pk,
            self.user.pk,
        )

    @patch("support.agents._llm_messages_create")
    def test_empty_reply_uses_fallback_and_logs(self, mock_llm):
        mock_llm.return_value = _text_response("")
        reply = self._run()
        self.assertEqual(reply, FALLBACK_REPLY)
        self.assertTrue(
            AgentLog.objects.filter(
                conversation=self.conv,
                event_type="final",
                message__icontains="empty model reply",
            ).exists(),
        )

    @patch("support.agents._llm_messages_create")
    def test_unknown_tool_error_then_fallback(self, mock_llm):
        mock_llm.side_effect = [
            _tool_response("not_a_real_tool", {}),
            _tool_response("not_a_real_tool", {}, tool_id="tool_2"),
        ]
        reply = self._run()
        self.assertEqual(reply, FALLBACK_REPLY)
        self.assertTrue(
            AgentLog.objects.filter(
                conversation=self.conv,
                event_type="tool_result",
                message__icontains="Unknown tool",
            ).exists(),
        )
        self.assertTrue(
            AgentLog.objects.filter(
                conversation=self.conv,
                event_type="final",
                message__icontains="tool error already returned once",
            ).exists(),
        )

    @patch("support.agents._llm_messages_create")
    def test_bad_tool_arguments_then_fallback(self, mock_llm):
        # check_delivery_status requires tracking_number and carrier.
        mock_llm.side_effect = [
            _tool_response("check_delivery_status", {}),
            _text_response("I will try again with tools"),
        ]
        # Second response is text but we end after error was returned once
        # only if second is tool_use. If second is text, use that text.
        # Re-set: error once then another tool_use forces fallback.
        mock_llm.side_effect = [
            _tool_response("check_delivery_status", {}),
            _tool_response(
                "check_delivery_status",
                {},
                tool_id="tool_2",
            ),
        ]
        reply = self._run()
        self.assertEqual(reply, FALLBACK_REPLY)
        self.assertTrue(
            AgentLog.objects.filter(
                conversation=self.conv,
                event_type="tool_result",
                message__icontains="Tool error",
            ).exists(),
        )

    @patch("support.agents._llm_messages_create")
    def test_max_six_tool_steps(self, mock_llm):
        responses = [
            _tool_response(
                "get_refund_history",
                {},
                tool_id=f"t{i}",
            )
            for i in range(MAX_TOOL_STEPS + 1)
        ]
        mock_llm.side_effect = responses
        reply = self._run()
        self.assertEqual(reply, FALLBACK_REPLY)
        self.assertTrue(
            AgentLog.objects.filter(
                conversation=self.conv,
                event_type="final",
                message__icontains="tool steps",
            ).exists(),
        )
        self.assertEqual(
            AgentLog.objects.filter(
                conversation=self.conv,
                event_type="tool_call",
            ).count(),
            MAX_TOOL_STEPS,
        )

    @patch("support.agents._llm_messages_create")
    def test_history_limited_to_last_20(self, mock_llm):
        for i in range(25):
            Message.objects.create(
                conversation=self.conv,
                role="user" if i % 2 == 0 else "agent",
                content=f"history-item-{i:02d}",
            )
        mock_llm.return_value = _text_response("All good")
        reply = self._run()
        self.assertEqual(reply, "All good")
        sent_messages = mock_llm.call_args.kwargs["messages"]
        self.assertLessEqual(len(sent_messages), 20)
        joined = "\n".join(str(m.get("content")) for m in sent_messages)
        self.assertIn("history-item-24", joined)
        self.assertNotIn("history-item-00", joined)

    @patch("support.agents.client.messages.create")
    def test_llm_retry_then_fallback(self, mock_create):
        mock_create.side_effect = [
            RuntimeError("timeout 1"),
            RuntimeError("timeout 2"),
        ]
        reply = self._run()
        self.assertEqual(reply, FALLBACK_REPLY)
        self.assertEqual(mock_create.call_count, 2)  # one retry
        self.assertTrue(
            AgentLog.objects.filter(
                conversation=self.conv,
                message__icontains="LLM error",
            ).exists(),
        )
