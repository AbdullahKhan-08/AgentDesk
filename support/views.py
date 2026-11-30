from django.shortcuts import render, get_object_or_404
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse, StreamingHttpResponse
from django.views.decorators.http import require_POST
import json

from orders.models import Order
from orders.views import serialize_order_refunds
from accounts.decorators import company_required
from support.models import Conversation, Message
from .agents import run_support_agent
from .event_queue import subscribe, unsubscribe, publish


@company_required
@require_POST
def chat(request, order_id):
    company = request.company
    data = json.loads(request.body)
    user_message = data.get("message")

    if not user_message:
        return JsonResponse({"error": "Empty message"}, status=400)
    order = get_object_or_404(Order, id=order_id, user=request.user)
    conversation, created = Conversation.objects.get_or_create(
        user=request.user, order=order
    )
    Message.objects.create(
        conversation=conversation, role="user", content=user_message
    )
    event = {
        "type": "user_message",
        "message": user_message,
        "name": request.user.first_name,
    }
    publish(conversation.pk, event)
    reply = run_support_agent(
        user_message, conversation.pk, order.pk, request.user.id
    )

    Message.objects.create(conversation=conversation, role="agent", content=reply)

    return JsonResponse({
        "reply": reply,
        "refunds": serialize_order_refunds(order),
        "company_id": company.pk,
    })


@staff_member_required
def dashboard(request):
    # Keep CoolBreeze staff dashboard behaviour. Company scoping comes later.
    if hasattr(request.user, "userprofile"):
        company = request.user.userprofile.company
    else:
        company = None
    conversations = Conversation.objects.all().order_by("-created_at")
    context = {
        "conversations": conversations,
        "company": company,
    }
    return render(request, "support/dashboard.html", context)


@staff_member_required
def dashboard_refund_statuses(request):
    """Light-poll JSON for staff dashboard refund status column."""
    items = []
    conversations = Conversation.objects.select_related("order").all()
    for conv in conversations:
        refund = conv.latest_refund
        items.append({
            "conversation_id": conv.pk,
            "refund_status": refund.status if refund else None,
            "refund_status_display": (
                refund.get_status_display() if refund else "—"
            ),
        })
    return JsonResponse({"items": items})


@staff_member_required
def conversation_detail(request, conversation_id):
    conversation = get_object_or_404(Conversation, id=conversation_id)
    messages = conversation.messages.order_by("created_at")
    agentlogs = conversation.agentlogs.order_by("created_at")
    company = None
    if hasattr(request.user, "userprofile"):
        company = request.user.userprofile.company

    context = {
        "conversation": conversation,
        "messages": messages,
        "agentlogs": agentlogs,
        "company": company,
    }
    return render(request, "support/conversation_detail.html", context)


@login_required
def conversation_stream(request, conversation_id):
    conversation = get_object_or_404(Conversation, id=conversation_id)

    def event_stream(conversation_id):
        q = subscribe(conversation_id)
        try:
            while True:
                event = q.get()
                yield f"data: {json.dumps(event)}\n\n"
        finally:
            unsubscribe(conversation_id, q)

    response = StreamingHttpResponse(
        event_stream(conversation.pk),
        content_type="text/event-stream",
    )
    response["Cache-Control"] = "no-cache"
    response["X-Accel-Buffering"] = "no"
    return response
