"""Company analytics computed only from that company's data."""

from __future__ import annotations

import re
from dataclasses import dataclass

from django.db.models import Avg, Count

from accounts.helpers import for_company
from orders.models import RefundRequest
from support.models import AgentLog, Conversation, Message

RISK_LEVEL_RE = re.compile(
    r"Risk\s*Level\s*:\s*(LOW|MEDIUM|HIGH)",
    re.IGNORECASE,
)


@dataclass
class CompanyAnalytics:
    has_data: bool
    total_conversations: int
    resolved_conversations: int
    resolution_rate: float | None
    needs_attention_count: int
    refund_pending: int
    refund_approved: int
    refund_denied: int
    risk_low: int
    risk_medium: int
    risk_high: int
    risk_unknown: int
    avg_messages: float | None


def compute_company_analytics(company) -> CompanyAnalytics:
    conversations = for_company(Conversation, company)
    total = conversations.count()
    if total == 0:
        return CompanyAnalytics(
            has_data=False,
            total_conversations=0,
            resolved_conversations=0,
            resolution_rate=None,
            needs_attention_count=0,
            refund_pending=0,
            refund_approved=0,
            refund_denied=0,
            risk_low=0,
            risk_medium=0,
            risk_high=0,
            risk_unknown=0,
            avg_messages=None,
        )

    manager_ids = set(
        AgentLog.objects.filter(
            conversation__company=company,
            event_type="manager",
        ).values_list("conversation_id", flat=True)
    )
    handoff_ids = set(
        AgentLog.objects.filter(
            conversation__company=company,
            event_type="human_handoff",
        ).values_list("conversation_id", flat=True)
    )
    # Resolved = no Manager Agent involvement and no Human Handoff.
    unresolved_ids = manager_ids | handoff_ids
    resolved = conversations.exclude(pk__in=unresolved_ids).count()
    resolution_rate = round((resolved / total) * 100, 1) if total else None
    needs_attention_count = conversations.filter(
        pk__in=handoff_ids,
    ).count()

    refunds = for_company(RefundRequest, company)
    refund_counts = {
        row["status"]: row["c"]
        for row in refunds.values("status").annotate(c=Count("id"))
    }

    risk_low = risk_medium = risk_high = risk_unknown = 0
    risk_logs = AgentLog.objects.filter(
        conversation__company=company,
        event_type="risk",
        message__icontains="Verdict:",
    ).order_by("conversation_id", "-created_at")
    seen_conversations: set[int] = set()
    for log in risk_logs:
        if log.conversation_id in seen_conversations:
            continue
        seen_conversations.add(log.conversation_id)
        match = RISK_LEVEL_RE.search(log.message or "")
        if not match:
            risk_unknown += 1
            continue
        level = match.group(1).upper()
        if level == "LOW":
            risk_low += 1
        elif level == "MEDIUM":
            risk_medium += 1
        elif level == "HIGH":
            risk_high += 1
        else:
            risk_unknown += 1

    avg = (
        Message.objects.filter(conversation__company=company)
        .values("conversation_id")
        .annotate(n=Count("id"))
        .aggregate(avg=Avg("n"))
        .get("avg")
    )
    avg_messages = round(float(avg), 1) if avg is not None else None

    return CompanyAnalytics(
        has_data=True,
        total_conversations=total,
        resolved_conversations=resolved,
        resolution_rate=resolution_rate,
        needs_attention_count=needs_attention_count,
        refund_pending=(
            refund_counts.get("pending", 0)
            + refund_counts.get("under_review", 0)
        ),
        refund_approved=refund_counts.get("approved", 0),
        refund_denied=refund_counts.get("denied", 0),
        risk_low=risk_low,
        risk_medium=risk_medium,
        risk_high=risk_high,
        risk_unknown=risk_unknown,
        avg_messages=avg_messages,
    )
