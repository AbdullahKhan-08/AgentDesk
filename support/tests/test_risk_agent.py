"""Part D: Risk Agent Low/Medium/High and failure behaviour."""

from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.files.base import ContentFile
from django.utils import timezone

from accounts.models import Company, UserProfile
from orders.models import Order, Product, RefundRequest
from support.agents import (
    RISK_FAILURE_VERDICT,
    execute_tool,
    run_risk_agent,
)
from support.models import AgentLog, Conversation, PolicyDocument
from support.tests.chroma_test_case import ChromaIsolatedTestCase


class RiskAgentBehaviourTests(ChromaIsolatedTestCase):
    def setUp(self):
        self.company = Company.objects.create(name="Risk Co")
        self.user = User.objects.create_user(
            username="risk_cust",
            password="test-pass",
        )
        UserProfile.objects.create(
            user=self.user,
            company=self.company,
            role=UserProfile.ROLE_CUSTOMER,
        )
        product = Product.objects.create(
            company=self.company,
            name="Risk AC",
            category="AC",
            price="100.00",
            in_stock=True,
        )
        self.order = Order.objects.create(
            company=self.company,
            user=self.user,
            order_number="RISK-1",
            product=product,
            product_name=product.name,
            amount="100.00",
            status="delivered",
            created_at=timezone.now(),
        )
        self.conv = Conversation.objects.create(
            company=self.company,
            user=self.user,
            order=self.order,
        )

    @patch(
        "support.agents.get_customer_risk_profile",
        return_value={
            "total_orders": 0,
            "total_refund_request": 0,
        },
    )
    def test_no_history_returns_low(self, _profile):
        verdict = run_risk_agent(self.conv.pk)
        self.assertIn("Risk Level: LOW", verdict)
        self.assertIn("LIMITED", verdict)
        self.assertTrue(
            AgentLog.objects.filter(
                conversation=self.conv,
                event_type="risk",
                message__icontains="Risk Level: LOW",
            ).exists(),
        )

    @patch("support.agents._llm_messages_create")
    @patch(
        "support.agents.get_customer_risk_profile",
        return_value={
            "total_orders": 3,
            "total_refund_request": 1,
        },
    )
    def test_risk_failure_returns_unavailable(self, _profile, mock_llm):
        mock_llm.side_effect = RuntimeError("risk down")
        verdict = run_risk_agent(self.conv.pk)
        self.assertIn("UNAVAILABLE", verdict)
        self.assertIn("UNDER_REVIEW", verdict)
        self.assertTrue(
            AgentLog.objects.filter(
                conversation=self.conv,
                event_type="risk",
                message__icontains="Risk agent error",
            ).exists(),
        )

    @patch("support.agents.run_manager_agent")
    def test_risk_failure_unclear_policy_handoff(self, mock_manager):
        doc = PolicyDocument(
            company=self.company,
            doc_type=PolicyDocument.DOC_TYPE_REFUND,
            title="Refund Policy",
            file_hash="risk_refund_hash",
            chunk_count=1,
        )
        doc.file.save(
            "refund.pdf",
            ContentFile(b"%PDF-1.4 refund"),
            save=False,
        )
        doc.save()
        mock_manager.return_value = (
            "Decision: UNDER_REVIEW\n"
            "Customer-safe reason: Policy unclear with risk unavailable.\n"
            "Internal notes: Risk failed."
        )
        result = execute_tool(
            "escalate_to_manager",
            {"case_summary": "Need refund"},
            conversation_id=self.conv.pk,
        )
        self.assertIn("company team will review", result.lower())
        refund = RefundRequest.objects.get(order=self.order)
        self.assertEqual(refund.status, "pending")
        self.assertTrue(
            AgentLog.objects.filter(
                conversation=self.conv,
                event_type="human_handoff",
            ).exists(),
        )
