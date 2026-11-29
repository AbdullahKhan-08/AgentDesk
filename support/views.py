from django.shortcuts import render, get_object_or_404
from orders.models import Order
from orders.views import serialize_order_refunds
from support.models import Conversation, Message
import json
from django.http import JsonResponse, StreamingHttpResponse
from .agents import run_support_agent
from django.contrib.admin.views.decorators import staff_member_required
from .event_queue import subscribe, unsubscribe, publish
# Create your views here.


def chat(request, order_id):
    if request.method == "POST":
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
        # send user message and converstation to LLM
        reply = run_support_agent(
            user_message, conversation.pk, order.pk, request.user.id
        )

        # storing the LLM reply
        Message.objects.create(conversation=conversation, role="agent", content=reply)

        return JsonResponse({
            "reply": reply,
            "refunds": serialize_order_refunds(order),
        })


@staff_member_required
def dashboard(request):
    conversations = Conversation.objects.all().order_by("-created_at")
    context = {
        'conversations': conversations,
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

@ staff_member_required
def conversation_detail(request, conversation_id):
    conversation = get_object_or_404(Conversation, id=conversation_id)
    messages = conversation.messages.order_by("created_at")
    agentlogs = conversation.agentlogs.order_by("created_at")

    context = {
        "conversation": conversation,
        "messages": messages,
        "agentlogs": agentlogs
    }
    return render(request, "support/conversation_detail.html", context)

def conversation_stream(request, conversation_id):
    def event_stream(conversation_id): # generator function yields the response
        q = subscribe(conversation_id)

        try:
            while True:
                event = q.get() # wait for the next event
            
                yield f"data: {json.dumps(event)}\n\n" # yield give one value at a time.
                # dumps create a JSON string from the event dictionary.
        finally:
            unsubscribe(conversation_id, q)
    response = StreamingHttpResponse(event_stream(conversation_id), content_type="text/event-stream")
    response["Cache-Control"] = "no-cache"
    response["X-Accel-Buffering"] = "no"
    return response