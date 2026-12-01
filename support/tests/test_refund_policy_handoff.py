"""Part C: no refund policy / unclear decision => Pending + Human Handoff."""

from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.files.base import ContentFile
from django.utils import timezone

from accounts.models import Company, UserProfile
from orders.models import Order, Product, RefundRequest
from support.agents import execute_tool
from support.models import AgentLog, Conversation, PolicyDocument
from support.tests.chroma_test_case import ChromaIsolatedTestCase


class NoRefundPolicyHandoffTests(ChromaIsolatedTestCase):
    def setUp(self):
        self.company = Company.objects.create(name="No Policy Co")
        self.user = User.objects.create_user(
            username="no_policy_cust",
            password="test-pass",
        )
        UserProfile.objects.create(
            user=self.user,
            company=self.company,
            role=UserProfile.ROLE_CUSTOMER,
        )
        product = Product.objects.create(
            company=self.company,
            name="No Policy AC",
            category="AC",
            price="200.00",
            in_stock=True,
        )
        self.order = Order.objects.create(
            company=self.company,
            user=self.user,
            order_number="NP-1",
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

    def test_no_refund_policy_keeps_pending_and_handoff(self):
        result = execute_tool(
            "escalate_to_manager",
            {"case_summary": "Customer wants a refund."},
            conversation_id=self.conv.pk,
        )
        self.assertIn("UNDER_REVIEW", result)
        self.assertIn("company team will review", result.lower())
        refund = RefundRequest.objects.get(order=self.order)
        self.assertEqual(refund.status, "pending")
        self.assertIsNone(refund.decided_at)
        self.assertTrue(
            AgentLog.objects.filter(
                conversation=self.conv,
                event_type="human_handoff",
            ).exists(),
        )

    @patch("support.agents.run_manager_agent")
    def test_unclear_manager_decision_keeps_pending_and_handoff(
        self,
        mock_manager,
    ):
        doc = PolicyDocument(
            company=self.company,
            doc_type=PolicyDocument.DOC_TYPE_REFUND,
            title="Refund Policy",
            file_hash="np_refund_hash",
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
            "Customer-safe reason: Policy is unclear.\n"
            "Internal notes: Cannot decide."
        )
        result = execute_tool(
            "escalate_to_manager",
            {"case_summary": "Customer wants a refund."},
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
