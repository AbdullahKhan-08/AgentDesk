import re
from datetime import timedelta

from django.utils import timezone

from orders.models import Order, RefundRequest
from .tracking_data import DELIVERY_DATA


def get_order_details(order_id, user_id=None, chat_order_id=None):
    # Ownership-checked lookup so Alex cannot see another customer's order.
    # chat_order_id locks this chat to one order page only.
    try:
        if chat_order_id is not None and int(order_id) != int(chat_order_id):
            return {
                "error": (
                    f"This chat is only for Order #{chat_order_id}. "
                    f"Order #{order_id} is outside this conversation. "
                    "Ask the customer to open that order's page instead."
                )
            }

        if user_id is not None:
            order = Order.objects.filter(id=order_id, user_id=user_id).first()
            if order is None:
                return {"error": "Order not found for this account."}
        else:
            order = Order.objects.get(id=order_id)

        return {
            "order_id": order.pk,
            "product_name": order.product_name,
            "amount": str(order.amount),
            "status": order.status,
            "carrier": order.carrier,
            "tracking_number": order.tracking_number,
            "delivery_address": order.delivery,
            "ordered_on": order.created_at.strftime("%d %b %Y"),
            "days_since_order": (timezone.now() - order.created_at).days,
        }
    except Order.DoesNotExist:
        return {"error": "Order not found for this account."}
    except Exception as exc:
        return f"Error retrieving order details: {exc}"


def get_refund_history(user_id):
    try:
        refunds = RefundRequest.objects.filter(user_id=user_id).order_by(
            "-created_at"
        )
        history = []
        for refund in refunds:
            history.append({
                "order_id": refund.order.pk,
                "product": refund.order.product_name,
                "reason": refund.reason,
                "status": refund.status,
                "requested_on": refund.created_at.strftime("%d %b %Y"),
                # False = seed/open request still needs first manager decision.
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


def check_delivery_status(tracking_number, carrier):
    try:
        default_response = {
            "status": "Unknown",
            "last_location": "Tracking info unavailable",
            "last_update": "N/A",
            "estimated_delivery": "Contact Carrier Directly",
            "delay_reason": "No updates from carrier",
        }
        result = DELIVERY_DATA.get(tracking_number, default_response)
        result["tracking_number"] = tracking_number
        result["carrier"] = carrier
        return result
    except Exception as exc:
        return f"Error checking delivery status: {exc}"


def get_customer_risk_profile(user_id, exclude_order_id=None):
    try:
        refunds = RefundRequest.objects.filter(user_id=user_id)
        orders = Order.objects.filter(user_id=user_id)

        # Ratio uses only past decided requests (approved/denied).
        decided = refunds.filter(status__in=["approved", "denied"])
        if exclude_order_id is not None:
            decided = decided.exclude(order_id=exclude_order_id)

        pending_qs = refunds.filter(status__in=["pending", "under_review"])
        if exclude_order_id is not None:
            # Current order's open request is shown separately, not in ratio.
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
            "user_id": user_id,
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
    return (
        RefundRequest.objects.filter(
            order=order,
            status__in=["pending", "under_review"],
        )
        .order_by("-created_at")
        .first()
    )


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
            order=order,
            user=user,
            reason=reason or "Customer requested a refund.",
            created_at=timezone.now(),
        )

    refund.status = status_map[parsed["decision"]]
    refund.customer_safe_reason = parsed["customer_safe_reason"]
    refund.internal_notes = parsed["internal_notes"]
    refund.decided_at = timezone.now()
    refund.save()
    return refund
