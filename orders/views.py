from django.shortcuts import render, get_object_or_404
from django.http import JsonResponse

from accounts.decorators import company_required
from accounts.helpers import for_company
from .models import Order, RefundRequest
from support.models import Conversation


def serialize_order_refunds(order):
    """Return refund rows for live UI updates from RefundRequest.status."""
    company = order.company
    refunds = RefundRequest.objects.filter(order=order).order_by("-created_at")
    if company is not None:
        refunds = for_company(refunds, company)
    return [
        {
            "id": refund.pk,
            "reason": refund.reason,
            "status": refund.status,
            "status_display": refund.get_status_display(),
        }
        for refund in refunds
    ]


@company_required
def orders_list(request):
    company = request.company
    orders = for_company(Order, company).filter(user=request.user)
    context = {
        "orders": orders,
        "company": company,
    }
    return render(request, "orders_list.html", context)


@company_required
def order_detail(request, id):
    company = request.company
    order = get_object_or_404(
        for_company(Order, company).filter(user=request.user),
        id=id,
    )
    refunds = for_company(RefundRequest, company).filter(
        order=order
    ).order_by("-created_at")
    try:
        conversation = for_company(Conversation, company).get(
            user=request.user,
            order=order,
        )
        previous_messages = conversation.messages.order_by("created_at")
    except Conversation.DoesNotExist:
        conversation = None
        previous_messages = []

    context = {
        "order": order,
        "refunds": refunds,
        "conversation": conversation,
        "previous_messages": previous_messages,
        "company": company,
    }
    return render(request, "order_detail.html", context)


@company_required
def order_refunds_api(request, id):
    """JSON refund history for the logged-in customer's order page."""
    company = request.company
    order = get_object_or_404(
        for_company(Order, company).filter(user=request.user),
        id=id,
    )
    return JsonResponse({"refunds": serialize_order_refunds(order)})
