import re
from datetime import timedelta

from django.utils import timezone

from accounts.helpers import for_company
from orders.models import Order, RefundRequest
from .event_queue import publish
from .models import AgentLog
from .tracking_data import DELIVERY_DATA

HANDOFF_REASON_MAX_LEN = 200
HANDOFF_CONFIRMATION = (
    "Human handoff recorded. Tell the customer the company team "
    "will look at the case."
)
HANDOFF_ALREADY = (
    "Human handoff is already recorded for this conversation. "
    "Tell the customer the company team will look at the case."
)


def get_order_details(order_number, conversation):
    """
    Lookup order for this conversation's company and customer only.
    company and customer come from Conversation, never from the AI.
    The visible order reference is order_number (not the internal pk).
    """
    try:
        company = conversation.company
        customer = conversation.user
        chat_order = conversation.order

        if chat_order is None:
            return {"error": "Order not found for this account."}

        provided = str(order_number or "").strip()
        if provided and provided not in {
            str(chat_order.order_number),
            str(chat_order.pk),
        }:
            return {
                "error": (
                    f"This chat is only for Order {chat_order.order_number}. "
                    "Ask the customer to open that order's page instead."
                )
            }

        order = (
            for_company(Order, company)
            .filter(id=chat_order.pk, user=customer)
            .first()
        )
        if order is None:
            return {"error": "Order not found for this account."}

        return {
            "order_number": order.order_number,
            "product_name": order.product_name,
            "amount": str(order.amount),
            "status": order.status,
            "carrier": order.carrier,
            "tracking_number": order.tracking_number,
            "delivery_address": order.delivery,
            "ordered_on": order.created_at.strftime("%d %b %Y"),
            "days_since_order": (timezone.now() - order.created_at).days,
        }
    except Exception as exc:
        return f"Error retrieving order details: {exc}"


def get_refund_history(conversation):
    """Refund history for the conversation customer within the company."""
    try:
        company = conversation.company
        customer = conversation.user
        refunds = (
            for_company(RefundRequest, company)
            .filter(user=customer)
            .select_related("order")
            .order_by("-created_at")
        )
        history = []
        for refund in refunds:
            history.append({
                "order_number": refund.order.order_number,
                "product": refund.order.product_name,
                "reason": refund.reason,
                "status": refund.status,
                "requested_on": refund.created_at.strftime("%d %b %Y"),
                "manager_decision_recorded": (
                    refund.decided_at is not None
                    or refund.status == "under_review"
                ),
            })
        return {
            "total_refund_request": len(history),
            "history": history,
        }
    except Exception as exc:
        return f"Error retrieving refund history: {exc}"


def request_human_handoff(reason, conversation):
    """
    Flag the conversation for human review.

    Conversation, customer and company come from Conversation on the
    server, never from the AI. Creates at most one Human Handoff
    AgentLog unless existing handoff logs were cleared.
    """
    if conversation is None:
        return "Tool error: conversation is required."

    reason_text = " ".join(str(reason or "").split()).strip()
    if not reason_text:
        return "Tool error: reason is required."
    if len(reason_text) > HANDOFF_REASON_MAX_LEN:
        reason_text = reason_text[:HANDOFF_REASON_MAX_LEN].rstrip()

    existing = AgentLog.objects.filter(
        conversation=conversation,
        event_type="human_handoff",
    ).exists()
    if existing:
        return HANDOFF_ALREADY

    message = f"Human Handoff: {reason_text}"
    AgentLog.objects.create(
        conversation=conversation,
        event_type="human_handoff",
        message=message,
    )
    publish(
        conversation.pk,
        {
            "type": "human_handoff",
            "message": message,
            "conversation_id": conversation.pk,
        },
        company_id=conversation.company_id,
    )
    return HANDOFF_CONFIRMATION


def check_delivery_status(tracking_number, carrier):
    try:
        default_response = {
            "status": "Unknown",
            "last_location": "Tracking info unavailable",
            "last_update": "N/A",
            "estimated_delivery": "Contact Carrier Directly",
            "delay_reason": "No updates from carrier",
        }
        result = dict(DELIVERY_DATA.get(tracking_number, default_response))
        result["tracking_number"] = tracking_number
        result["carrier"] = carrier
        return result
    except Exception as exc:
        return f"Error checking delivery status: {exc}"


def get_customer_risk_profile(conversation, exclude_order_id=None):
    """Risk profile for the conversation customer within the company only."""
    try:
        company = conversation.company
        customer = conversation.user
        if exclude_order_id is None:
            exclude_order_id = conversation.order_id

        refunds = for_company(RefundRequest, company).filter(user=customer)
        orders = for_company(Order, company).filter(user=customer)

        decided = refunds.filter(status__in=["approved", "denied"])
        if exclude_order_id is not None:
            decided = decided.exclude(order_id=exclude_order_id)

        pending_qs = refunds.filter(status__in=["pending", "under_review"])
        if exclude_order_id is not None:
            current_open = pending_qs.filter(order_id=exclude_order_id).count()
            pending_other = pending_qs.exclude(order_id=exclude_order_id).count()
        else:
            current_open = 0
            pending_other = pending_qs.count()

        recent_refunds = decided.filter(
            created_at__gte=timezone.now() - timedelta(days=90)
        ).count()
        denied = decided.filter(status="denied").count()
        approved = decided.filter(status="approved").count()

        total_orders = orders.count()
        total_decided = decided.count()
        if total_orders > 0:
            refund_to_order_ratio = round(total_decided / total_orders, 2)
        else:
            refund_to_order_ratio = 0

        return {
            "total_orders": total_orders,
            "total_refund_request": total_decided,
            "pending_requests": pending_other + current_open,
            "current_order_open_requests": current_open,
            "refunds_last_90_days": recent_refunds,
            "denied_refunds": denied,
            "approved_refunds": approved,
            "refund_to_order_ratio": refund_to_order_ratio,
        }
    except Exception as exc:
        return f"Error retrieving customer risk profile: {exc}"


def parse_manager_decision(manager_text: str) -> dict:
    """Parse Decision / Customer-safe reason / Internal notes from manager reply."""
    text = manager_text or ""
    decision = None
    match = re.search(
        r"(?im)^\s*Decision:\s*(APPROVE|DENY|UNDER_REVIEW)\b",
        text,
    )
    if match:
        decision = match.group(1).upper()

    customer_safe = ""
    match_safe = re.search(
        r"(?is)Customer-safe reason:\s*(.*?)(?:\n\s*Internal notes:|\Z)",
        text,
    )
    if match_safe:
        customer_safe = match_safe.group(1).strip()

    internal = ""
    match_notes = re.search(r"(?is)Internal notes:\s*(.*)\Z", text)
    if match_notes:
        internal = match_notes.group(1).strip()

    return {
        "decision": decision,
        "customer_safe_reason": customer_safe,
        "internal_notes": internal,
    }


def get_open_refund_for_order(order):
    company = order.company
    qs = RefundRequest.objects.filter(
        order=order,
        status__in=["pending", "under_review"],
    )
    if company is not None:
        qs = for_company(qs, company)
    return qs.order_by("-created_at").first()


def save_manager_decision_to_refund(order, user, manager_text, reason=None):
    """
    Update or create the order's refund request from the manager reply.
    Returns the saved RefundRequest, or None if Decision line is missing.
    """
    parsed = parse_manager_decision(manager_text)
    status_map = {
        "APPROVE": "approved",
        "DENY": "denied",
        "UNDER_REVIEW": "under_review",
    }
    if parsed["decision"] not in status_map:
        return None

    refund = get_open_refund_for_order(order)
    if refund is None:
        refund = RefundRequest(
            company=order.company,
            order=order,
            user=user,
            reason=reason or "Customer requested a refund.",
            created_at=timezone.now(),
        )

    refund.company = order.company
    refund.status = status_map[parsed["decision"]]
    refund.customer_safe_reason = parsed["customer_safe_reason"]
    refund.internal_notes = parsed["internal_notes"]
    refund.decided_at = timezone.now()
    refund.save()
    return refund
