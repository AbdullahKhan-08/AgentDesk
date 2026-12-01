"""Part B: refund tool transaction and status rules."""

from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone

from accounts.models import Company, UserProfile
from orders.models import Order, Product, RefundRequest
from support.tools import (
    apply_manager_refund_decision,
    ensure_pending_refund_for_escalation,
)


class RefundToolRulesTests(TestCase):
    def setUp(self):
        self.company = Company.objects.create(name="Refund Rules Co")
        self.user = User.objects.create_user(
            username="refund_rules_cust",
            password="test-pass",
        )
        self.other = User.objects.create_user(
            username="refund_rules_other",
            password="test-pass",
        )
        UserProfile.objects.create(
            user=self.user,
            company=self.company,
            role=UserProfile.ROLE_CUSTOMER,
        )
        UserProfile.objects.create(
            user=self.other,
            company=self.company,
            role=UserProfile.ROLE_CUSTOMER,
        )
        product = Product.objects.create(
            company=self.company,
            name="Refund AC",
            category="AC",
            price="500.00",
            in_stock=True,
        )
        self.order = Order.objects.create(
            company=self.company,
            user=self.user,
            order_number="RF-1",
            product=product,
            product_name=product.name,
            amount="500.00",
            status="delivered",
            delivered_date=timezone.localdate(),
            created_at=timezone.now(),
        )

    def test_cancelled_order_can_prepare_pending_refund(self):
        self.order.status = "cancelled"
        self.order.delivered_date = None
        self.order.save(update_fields=["status", "delivered_date"])
        result = ensure_pending_refund_for_escalation(
            self.order,
            self.user,
        )
        self.assertTrue(result["ok"])
        self.assertEqual(RefundRequest.objects.count(), 1)
        self.assertEqual(result["refund"].status, "pending")

    def test_order_must_belong_to_customer(self):
        result = ensure_pending_refund_for_escalation(
            self.order,
            self.other,
        )
        self.assertFalse(result["ok"])
        self.assertIn("does not belong", result["error"])

    def test_no_second_pending_refund(self):
        first = ensure_pending_refund_for_escalation(self.order, self.user)
        self.assertTrue(first["ok"])
        second = ensure_pending_refund_for_escalation(self.order, self.user)
        self.assertTrue(second["ok"])
        self.assertFalse(second["created"])
        self.assertEqual(first["refund"].pk, second["refund"].pk)
        self.assertEqual(
            RefundRequest.objects.filter(
                order=self.order,
                status="pending",
            ).count(),
            1,
        )

    def test_approve_moves_pending_to_approved_once(self):
        ensure_pending_refund_for_escalation(self.order, self.user)
        text = (
            "Decision: APPROVE\n"
            "Customer-safe reason: Full refund approved.\n"
            "Internal notes: Policy matched."
        )
        result = apply_manager_refund_decision(
            self.order,
            self.user,
            text,
        )
        self.assertTrue(result["ok"])
        refund = result["refund"]
        self.assertEqual(refund.status, "approved")
        self.assertIsNotNone(refund.decided_at)
        self.assertIn("500.00", refund.internal_notes)

        again = apply_manager_refund_decision(
            self.order,
            self.user,
            text,
        )
        self.assertFalse(again["ok"])
        self.assertIn("No Pending refund", again["error"])
        self.assertEqual(
            RefundRequest.objects.filter(
                order=self.order,
                status="approved",
            ).count(),
            1,
        )

    def test_deny_moves_pending_to_denied(self):
        ensure_pending_refund_for_escalation(self.order, self.user)
        text = (
            "Decision: DENY\n"
            "Customer-safe reason: Outside the window.\n"
            "Internal notes: Clear deny."
        )
        result = apply_manager_refund_decision(
            self.order,
            self.user,
            text,
        )
        self.assertTrue(result["ok"])
        self.assertEqual(result["refund"].status, "denied")

    def test_under_review_does_not_change_pending(self):
        pending = ensure_pending_refund_for_escalation(
            self.order,
            self.user,
        )["refund"]
        text = (
            "Decision: UNDER_REVIEW\n"
            "Customer-safe reason: Needs more checks.\n"
            "Internal notes: Unclear."
        )
        result = apply_manager_refund_decision(
            self.order,
            self.user,
            text,
        )
        self.assertFalse(result["ok"])
        pending.refresh_from_db()
        self.assertEqual(pending.status, "pending")
        self.assertIsNone(pending.decided_at)

    def test_refund_twice_on_one_order_fails_safely(self):
        ensure_pending_refund_for_escalation(self.order, self.user)
        apply_manager_refund_decision(
            self.order,
            self.user,
            "Decision: APPROVE\nCustomer-safe reason: Done.\nInternal notes: x",
        )
        second_prep = ensure_pending_refund_for_escalation(
            self.order,
            self.user,
        )
        self.assertFalse(second_prep["ok"])
        self.assertIn("already recorded", second_prep["error"])
