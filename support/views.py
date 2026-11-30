"""Customer chat and company-admin live dashboard / analytics views."""

from __future__ import annotations

import json
import logging

from django.core.paginator import Paginator
from django.http import JsonResponse, StreamingHttpResponse
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_POST

from accounts.decorators import company_admin_required, company_required
from accounts.helpers import for_company
from orders.models import Order
from orders.views import serialize_order_refunds
from support.analytics import compute_company_analytics
from support.event_queue import (
    subscribe,
    subscribe_company,
    unsubscribe,
    unsubscribe_company,
)
from support.models import Conversation, Message
from .agents import run_support_agent
from .event_queue import publish

logger = logging.getLogger(__name__)

# SSE works in one server process only (see support/event_queue.py and README).
DASHBOARD_PAGE_SIZE = 20


def _customer_display_name(user) -> str:
    return (user.first_name or "").strip() or user.username


@company_required
@require_POST
def chat(request, order_id):
    company = request.company
    data = json.loads(request.body)
    user_message = data.get("message")

    if not user_message:
        return JsonResponse({"error": "Empty message"}, status=400)

    order = get_object_or_404(
        for_company(Order, company).filter(user=request.user),
        id=order_id,
    )
    conversation, created = Conversation.objects.get_or_create(
        user=request.user,
        order=order,
        defaults={"company": company},
    )
    if conversation.company_id is None:
        conversation.company = company
        conversation.save(update_fields=["company"])

    Message.objects.create(
        conversation=conversation, role="user", content=user_message
    )
    event = {
        "type": "user_message",
        "message": user_message,
        "name": _customer_display_name(request.user),
    }
    publish(conversation.pk, event, company_id=company.pk)
    reply = run_support_agent(
        user_message, conversation.pk, order.pk, request.user.id
    )

    Message.objects.create(conversation=conversation, role="agent", content=reply)

    return JsonResponse({
        "reply": reply,
        "refunds": serialize_order_refunds(order),
    })


@company_admin_required
def dashboard(request):
    """Company conversations, newest first, 20 per page."""
    company = request.company
    qs = (
        for_company(Conversation, company)
        .select_related("user", "order")
        .order_by("-created_at")
    )
    paginator = Paginator(qs, DASHBOARD_PAGE_SIZE)
    page_obj = paginator.get_page(request.GET.get("page"))
    return render(
        request,
        "support/dashboard.html",
        {
            "conversations": page_obj,
            "page_obj": page_obj,
            "company": company,
        },
    )


@company_admin_required
def dashboard_refund_statuses(request):
    """Light-poll JSON for company dashboard refund status column."""
    company = request.company
    conversations = for_company(Conversation, company).select_related("order")
    items = []
    for conv in conversations:
        refund = conv.latest_refund
        items.append({
            "conversation_id": conv.pk,
            "refund_status": refund.status if refund else None,
            "refund_status_display": (
                refund.get_status_display() if refund else "-"
            ),
            "needs_attention": conv.needs_attention,
        })
    return JsonResponse({"items": items})


@company_admin_required
def conversation_detail(request, conversation_id):
    company = request.company
    conversation = get_object_or_404(
        for_company(Conversation, company).select_related("user", "order"),
        id=conversation_id,
    )
    messages = conversation.messages.order_by("created_at")
    agentlogs = conversation.agentlogs.order_by("created_at")
    return render(
        request,
        "support/conversation_detail.html",
        {
            "conversation": conversation,
            "messages": messages,
            "agentlogs": agentlogs,
            "company": company,
            "customer_display_name": _customer_display_name(conversation.user),
        },
    )


@company_admin_required
def conversation_stream(request, conversation_id):
    """
    SSE for one conversation. Only events for this company are reachable
    because the conversation is loaded via for_company.
    SSE works in one server process only.
    """
    company = request.company
    conversation = get_object_or_404(
        for_company(Conversation, company),
        id=conversation_id,
    )

    def event_stream(stream_conversation_id):
        q = subscribe(stream_conversation_id)
        try:
            while True:
                event = q.get()
                yield f"data: {json.dumps(event)}\n\n"
        finally:
            unsubscribe(stream_conversation_id, q)

    response = StreamingHttpResponse(
        event_stream(conversation.pk),
        content_type="text/event-stream",
    )
    response["Cache-Control"] = "no-cache"
    response["X-Accel-Buffering"] = "no"
    return response


@company_admin_required
def company_stream(request):
    """
    SSE for the company conversation list.
    Each connection receives only this company's events.
    SSE works in one server process only.
    """
    company = request.company

    def event_stream(stream_company_id):
        q = subscribe_company(stream_company_id)
        try:
            while True:
                event = q.get()
                yield f"data: {json.dumps(event)}\n\n"
        finally:
            unsubscribe_company(stream_company_id, q)

    response = StreamingHttpResponse(
        event_stream(company.pk),
        content_type="text/event-stream",
    )
    response["Cache-Control"] = "no-cache"
    response["X-Accel-Buffering"] = "no"
    return response


@company_admin_required
def analytics(request):
    company = request.company
    stats = compute_company_analytics(company)
    return render(
        request,
        "support/analytics.html",
        {
            "company": company,
            "stats": stats,
        },
    )
