import logging
import re
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from accounts.helpers import for_company
from orders.models import Order, RefundRequest
from .event_queue import publish
from .models import AgentLog
from .tracking_data import DELIVERY_DATA

logger = logging.getLogger(__name__)

ALLOWED_MANAGER_DECISIONS = frozenset({"APPROVE", "DENY"})

# Unused delivered refund window (days from delivered_date, not order date).
UNUSED_REFUND_WINDOW_DAYS = 30

# Customer damage/defect claims are never proof for APPROVE.
_DEFECT_CLAIM_RE = re.compile(
    r"(?i)\b("
    r"cooling\s+is\s+weak|weak\s+cooling|damaged|defective|defect|"
    r"broken|faulty|not\s+working|doesn'?t\s+work|does\s+not\s+work|"
    r"not\s+cooling|poor\s+cooling"
    r")\b",
)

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

        delivered_date = (
            order.delivered_date.isoformat()
            if order.delivered_date
            else "delivery date unknown"
        )
        return {
            "order_number": order.order_number,
            "product_name": order.product_name,
            "amount": str(order.amount),
            "status": order.status,
            "carrier": order.carrier,
            "tracking_number": order.tracking_number,
            "delivery_address": order.delivery,
            "ordered_on": order.created_at.strftime("%d %b %Y"),
            "delivered_date": delivered_date,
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


def get_pending_refund_for_order(order):
    """Return the single Pending refund for this order, if any."""
    company = order.company
    qs = RefundRequest.objects.filter(order=order, status="pending")
    if company is not None:
        qs = for_company(qs, company)
    return qs.order_by("-created_at").first()


def get_open_refund_for_order(order):
    """Pending or under_review refund for this order (newest first)."""
    company = order.company
    qs = RefundRequest.objects.filter(
        order=order,
        status__in=["pending", "under_review"],
    )
    if company is not None:
        qs = for_company(qs, company)
    return qs.order_by("-created_at").first()


def delivered_date_label(order) -> str:
    """ISO date or the exact words required in Manager case summaries."""
    if order.delivered_date:
        return order.delivered_date.isoformat()
    return "delivery date unknown"


def enrich_case_summary_with_delivery(case_summary: str, order) -> str:
    """
    Ensure the Manager always sees delivered_date or
    'delivery date unknown'. Never invent a date from the order date.
    """
    label = delivered_date_label(order)
    base = (case_summary or "").strip()
    marker = f"delivered_date: {label}"
    if marker in base or (
        label == "delivery date unknown"
        and "delivery date unknown" in base.lower()
        and "delivered_date:" in base.lower()
    ):
        return base
    return f"{base}\nOrder delivered_date: {label}".strip()


def case_depends_on_defect_claim(case_summary: str) -> bool:
    """True when the case rests on a customer damage/defect claim."""
    return bool(_DEFECT_CLAIM_RE.search(case_summary or ""))


def order_facts_allow_approve(order, case_summary: str = "") -> dict:
    """
    Server-side APPROVE guard from order facts alone.

    APPROVE only when clearly entitled:
    - cancelled (company cancel before delivery),
    - pending with no carrier and no tracking,
    - delivered unused within UNUSED_REFUND_WINDOW_DAYS from delivered_date.

    Never uses order.created_at as a stand-in for delivery date.
    """
    if case_depends_on_defect_claim(case_summary):
        return {
            "ok": False,
            "error": (
                "Case depends on a customer damage or defect claim. "
                "Customer text is not proof. Keep Pending for human review."
            ),
        }

    status = (order.status or "").lower()
    carrier = (order.carrier or "").strip()
    tracking = (order.tracking_number or "").strip()

    if status == "cancelled":
        # Cancelled before delivery: no delivered product in hand.
        return {"ok": True}

    if status == "pending" and not carrier and not tracking:
        return {"ok": True}

    if status == "delivered":
        if order.delivered_date is None:
            return {
                "ok": False,
                "error": (
                    "delivered_date is missing; cannot check the policy "
                    "window from order facts. Keep Pending for human review."
                ),
            }
        days = (timezone.localdate() - order.delivered_date).days
        if days < 0 or days > UNUSED_REFUND_WINDOW_DAYS:
            return {
                "ok": False,
                "error": (
                    "Delivered order is outside the unused refund window "
                    "counted from delivered_date."
                ),
            }
        return {"ok": True}

    return {
        "ok": False,
        "error": (
            "Order facts alone do not clearly entitle APPROVE under "
            "policy. Keep Pending for human review."
        ),
    }


def ensure_pending_refund_for_escalation(order, user, reason=None) -> dict:
    """
    Prepare a Pending refund for the Manager flow.

    Returns {"ok": True, "refund": ...} or {"ok": False, "error": "..."}.
    Does not create a second Pending refund.
    Cancelled orders may escalate (company cancel before delivery).
    """
    order = (
        Order.objects.select_related("company", "user")
        .filter(pk=order.pk)
        .first()
    )
    if order is None:
        return {"ok": False, "error": "Order not found."}
    if order.user_id != user.pk:
        return {
            "ok": False,
            "error": "Order does not belong to this customer.",
        }

    decided = RefundRequest.objects.filter(
        order=order,
        status__in=["approved", "denied"],
    )
    if order.company_id is not None:
        decided = for_company(decided, order.company)
    if decided.exists():
        return {
            "ok": False,
            "error": (
                "A refund decision was already recorded for this order. "
                "Do not escalate again."
            ),
        }

    pending = get_pending_refund_for_order(order)
    if pending is not None:
        return {"ok": True, "refund": pending, "created": False}

    refund = RefundRequest.objects.create(
        company=order.company,
        order=order,
        user=user,
        reason=reason or "Customer requested a refund.",
        status="pending",
        created_at=timezone.now(),
    )
    return {"ok": True, "refund": refund, "created": True}


def apply_manager_refund_decision(
    order,
    user,
    manager_text,
    case_summary: str = "",
) -> dict:
    """
    Apply Manager APPROVE/DENY inside one transaction.

    Rules: order belongs to customer, exactly one Pending refund, status
    moves only Pending to Approved or Denied, full amount only. APPROVE
    also requires order_facts_allow_approve. Returns
    {"ok": True, "refund": ...} or
    {"ok": False, "error": "...", "refund": pending_or_None}.
    """
    parsed = parse_manager_decision(manager_text)
    decision = parsed["decision"]
    if decision not in ALLOWED_MANAGER_DECISIONS:
        return {
            "ok": False,
            "error": (
                "Manager decision must be APPROVE or DENY. "
                f"Got: {decision or 'missing'}."
            ),
            "refund": get_pending_refund_for_order(order),
            "decision": decision,
        }

    status_map = {"APPROVE": "approved", "DENY": "denied"}

    try:
        with transaction.atomic():
            locked_order = (
                Order.objects.select_for_update()
                .select_related("company", "user")
                .get(pk=order.pk)
            )
            if locked_order.user_id != user.pk:
                return {
                    "ok": False,
                    "error": "Order does not belong to this customer.",
                    "refund": None,
                    "decision": decision,
                }

            if decision == "APPROVE":
                allowed = order_facts_allow_approve(
                    locked_order,
                    case_summary,
                )
                if not allowed.get("ok"):
                    return {
                        "ok": False,
                        "error": allowed.get("error")
                        or "APPROVE not allowed from order facts.",
                        "refund": get_pending_refund_for_order(locked_order),
                        "decision": decision,
                    }

            pending_qs = RefundRequest.objects.select_for_update().filter(
                order=locked_order,
                status="pending",
            )
            if locked_order.company_id is not None:
                pending_qs = for_company(pending_qs, locked_order.company)
            pending = pending_qs.order_by("-created_at").first()
            if pending is None:
                return {
                    "ok": False,
                    "error": "No Pending refund exists for this order.",
                    "refund": None,
                    "decision": decision,
                }

            # Full amount only: record the full order amount in notes.
            amount_note = (
                f"Full refund amount: {locked_order.amount}."
            )
            notes = parsed["internal_notes"] or ""
            if amount_note not in notes:
                notes = f"{notes}\n{amount_note}".strip()

            pending.status = status_map[decision]
            pending.customer_safe_reason = parsed["customer_safe_reason"]
            pending.internal_notes = notes
            pending.decided_at = timezone.now()
            pending.save(
                update_fields=[
                    "status",
                    "customer_safe_reason",
                    "internal_notes",
                    "decided_at",
                ],
            )
            return {
                "ok": True,
                "refund": pending,
                "decision": decision,
            }
    except Exception as exc:
        logger.error("Refund decision failed: %s", exc)
        return {
            "ok": False,
            "error": f"Refund decision failed: {exc}",
            "refund": get_pending_refund_for_order(order),
            "decision": decision,
        }


def save_manager_decision_to_refund(order, user, manager_text, reason=None):
    """
    Compatibility wrapper: apply APPROVE/DENY to the Pending refund.
    Returns the RefundRequest on success, or None on failure.
    """
    result = apply_manager_refund_decision(order, user, manager_text)
    if result.get("ok"):
        return result["refund"]
    return None
