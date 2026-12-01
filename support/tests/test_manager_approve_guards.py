"""Manager APPROVE guards: delivered_date, defect claims, cancelled approve."""

from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.files.base import ContentFile
from django.test import TestCase
from django.utils import timezone

from accounts.models import Company, UserProfile
from orders.models import Order, Product, RefundRequest
from support.agents import execute_tool
from support.models import AgentLog, Conversation, PolicyDocument


def _attach_refund_policy(company: Company, suffix: str) -> None:
    doc = PolicyDocument(
        company=company,
        doc_type=PolicyDocument.DOC_TYPE_REFUND,
        title="Refund Policy",
        file_hash=f"mgr_guard_{suffix}",
        chunk_count=1,
    )
    doc.file.save(
        f"refund_{suffix}.pdf",
        ContentFile(b"%PDF-1.4 refund"),
        save=False,
    )
    doc.save()


class ManagerApproveGuardTests(TestCase):
    def setUp(self):
        self.company = Company.objects.create(name="Mgr Guard Co")
        self.user = User.objects.create_user(
            username="mgr_guard_cust",
            password="test-pass",
        )
        UserProfile.objects.create(
            user=self.user,
            company=self.company,
            role=UserProfile.ROLE_CUSTOMER,
        )
        self.product = Product.objects.create(
            company=self.company,
            name="Guard AC",
            category="AC",
            price="300.00",
            in_stock=True,
        )
        _attach_refund_policy(self.company, "base")

    def _make_order(self, **kwargs) -> Order:
        defaults = {
            "company": self.company,
            "user": self.user,
            "order_number": "MG-1",
            "product": self.product,
            "product_name": self.product.name,
            "amount": "300.00",
            "status": "delivered",
            "created_at": timezone.now(),
        }
        defaults.update(kwargs)
        return Order.objects.create(**defaults)

    def _make_conv(self, order: Order) -> Conversation:
        return Conversation.objects.create(
            company=self.company,
            user=self.user,
            order=order,
        )

    def _assert_pending_with_handoff(self, order, conv, result):
        self.assertIn("company team will review", result.lower())
        refund = RefundRequest.objects.get(order=order)
        self.assertEqual(refund.status, "pending")
        self.assertIsNone(refund.decided_at)
        self.assertTrue(
            AgentLog.objects.filter(
                conversation=conv,
                event_type="human_handoff",
            ).exists(),
        )

    @patch("support.agents.run_manager_agent")
    def test_delivered_defect_claim_stays_pending_with_handoff(
        self,
        mock_manager,
    ):
        order = self._make_order(
            order_number="MG-DEF",
            delivered_date=timezone.localdate() - timedelta(days=3),
        )
        conv = self._make_conv(order)
        mock_manager.return_value = (
            "Decision: APPROVE\n"
            "Customer-safe reason: Full refund approved.\n"
            "Internal notes: Should be blocked by defect claim."
        )
        result = execute_tool(
            "escalate_to_manager",
            {
                "case_summary": (
                    "Customer says the cooling is weak and wants a refund. "
                    "Order delivered."
                ),
            },
            conversation_id=conv.pk,
        )
        self._assert_pending_with_handoff(order, conv, result)
        sent = mock_manager.call_args[0][0]
        self.assertIn("delivered_date", sent.lower())
        self.assertRegex(
            sent,
            r"\d{4}-\d{2}-\d{2}|delivery date unknown",
        )

    @patch("support.agents.run_manager_agent")
    def test_delivered_unknown_date_window_stays_pending_with_handoff(
        self,
        mock_manager,
    ):
        order = self._make_order(
            order_number="MG-NODATE",
            delivered_date=None,
        )
        conv = self._make_conv(order)
        mock_manager.return_value = (
            "Decision: APPROVE\n"
            "Customer-safe reason: Within 30 days.\n"
            "Internal notes: Should be blocked; no delivered_date."
        )
        result = execute_tool(
            "escalate_to_manager",
            {
                "case_summary": (
                    "Customer wants a refund for unused product within "
                    "the 30 day window after delivery."
                ),
            },
            conversation_id=conv.pk,
        )
        self._assert_pending_with_handoff(order, conv, result)
        sent = mock_manager.call_args[0][0]
        self.assertIn("delivery date unknown", sent)

    @patch("support.agents.run_manager_agent")
    def test_cancelled_by_company_is_approved(self, mock_manager):
        order = self._make_order(
            order_number="MG-CAN",
            status="cancelled",
            delivered_date=None,
            carrier="",
            tracking_number="",
        )
        conv = self._make_conv(order)
        mock_manager.return_value = (
            "Decision: APPROVE\n"
            "Customer-safe reason: Full refund for cancelled order.\n"
            "Internal notes: Company cancelled before delivery."
        )
        result = execute_tool(
            "escalate_to_manager",
            {
                "case_summary": (
                    "Company cancelled this order before delivery. "
                    "Customer wants a full refund."
                ),
            },
            conversation_id=conv.pk,
        )
        self.assertIn("APPROVE", result)
        refund = RefundRequest.objects.get(order=order)
        self.assertEqual(refund.status, "approved")
        self.assertIsNotNone(refund.decided_at)

    @patch("support.agents.run_manager_agent")
    def test_final_refund_cannot_be_changed_by_later_message(
        self,
        mock_manager,
    ):
        order = self._make_order(
            order_number="MG-FINAL",
            status="pending",
            carrier="",
            tracking_number="",
            delivered_date=None,
        )
        conv = self._make_conv(order)
        mock_manager.return_value = (
            "Decision: APPROVE\n"
            "Customer-safe reason: Pending order refund approved.\n"
            "Internal notes: No shipment."
        )
        first = execute_tool(
            "escalate_to_manager",
            {"case_summary": "Pending order, no carrier, want refund."},
            conversation_id=conv.pk,
        )
        self.assertIn("APPROVE", first)
        refund = RefundRequest.objects.get(order=order)
        self.assertEqual(refund.status, "approved")
        decided_at = refund.decided_at

        mock_manager.return_value = (
            "Decision: DENY\n"
            "Customer-safe reason: Changed mind.\n"
            "Internal notes: Must not apply."
        )
        second = execute_tool(
            "escalate_to_manager",
            {
                "case_summary": (
                    "Please deny the refund now. Later message."
                ),
            },
            conversation_id=conv.pk,
        )
        self.assertIn("already recorded", second.lower())
        refund.refresh_from_db()
        self.assertEqual(refund.status, "approved")
        self.assertEqual(refund.decided_at, decided_at)
        self.assertEqual(
            RefundRequest.objects.filter(order=order).count(),
            1,
        )
