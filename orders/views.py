from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404, render

from accounts.decorators import customer_required
from accounts.helpers import for_company
from support.models import Conversation, PolicyDocument

from support.tools import refund_status_label

from .models import Order, RefundRequest


def serialize_order_refunds(order):
    """Return refund rows for live UI updates from RefundRequest.status."""
    company = order.company
    refunds = RefundRequest.objects.filter(order=order).order_by("-created_at")
    if company is not None:
        refunds = for_company(refunds, company)
    rows = []
    for refund in refunds:
        label = refund_status_label(refund.status)
        rows.append({
            "id": refund.pk,
            "reason": refund.reason,
            "status": label.lower(),
            "status_display": label,
        })
    return rows


@customer_required
def orders_list(request):
    company = request.company
    orders = (
        for_company(Order, company)
        .filter(user=request.user)
        .order_by("-created_at")
    )
    context = {
        "orders": orders,
        "company": company,
    }
    return render(request, "orders_list.html", context)


@customer_required
def order_detail(request, id):
    company = request.company
    order = get_object_or_404(
        for_company(Order, company).filter(user=request.user),
        id=id,
    )
    refunds = for_company(RefundRequest, company).filter(
        order=order,
    ).order_by("-created_at")
    latest_refund = refunds.first()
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
        "latest_refund": latest_refund,
        "conversation": conversation,
        "previous_messages": previous_messages,
        "company": company,
    }
    return render(request, "order_detail.html", context)


@customer_required
def order_refunds_api(request, id):
    """JSON refund history for the logged-in customer's order page."""
    company = request.company
    order = get_object_or_404(
        for_company(Order, company).filter(user=request.user),
        id=id,
    )
    return JsonResponse({"refunds": serialize_order_refunds(order)})


@customer_required
def customer_policies(request):
    """Read-only list of this company's policy documents."""
    company = request.company
    documents = for_company(PolicyDocument, company).order_by(
        "doc_type",
        "title",
    )
    return render(
        request,
        "customer_policies.html",
        {
            "company": company,
            "documents": documents,
        },
    )


@customer_required
def customer_policy_file(request, pk):
    """Serve a policy PDF for reading; other companies get 404."""
    company = request.company
    document = get_object_or_404(
        for_company(PolicyDocument, company),
        pk=pk,
    )
    if not document.file:
        raise Http404
    try:
        return FileResponse(
            document.file.open("rb"),
            as_attachment=False,
            filename=document.file.name.split("/")[-1],
            content_type="application/pdf",
        )
    except FileNotFoundError as exc:
        raise Http404 from exc
