from orders.models import Order,RefundRequest
from django.utils import timezone
from .tracking_data import DELIVERY_DATA

def get_order_details(order_id):
# we use try and except,if someone gives and agent a wrong order id then this patch will handle it. 
    try:
        order = Order.objects.get(id=order_id)
        return {
            "order_id": order.pk,
            "product_name":order.product_name,
            "amount": str(order.amount),
            "status":order.status,
            "carrier":order.carrier,
            "tracking_number":order.tracking_number,
            "delivery_address":order.delivery,
            "ordered_on":order.created_at.strftime("%d %b %Y"), #18 october 2026
            "days_since_order": (timezone.now() - order.created_at).days, #20 days for e.g.

        }
    except Order.DoesNotExist:
        return {"error": f"Order #{order_id} not found."}


def get_refund_history(user_id):
    refunds = RefundRequest.objects.filter(user_id=user_id).order_by("-created_at")
    history = []
    for refund in refunds:
        history.append({
            "order_id":refund.order.pk,
            "product":refund.order.product_name,
            "reason":refund.reason,
            "status":refund.status,
            "requested_on":refund.created_at.strftime("%d %b %Y")
        })
    return {
        "total_refund_request":len(history),
        "history":history,
    }
    
def check_delivery_status(tracking_number,carrier):
    default_response = {
            "status": "Unknown",
            "last_location": "Tracking info unavailable",
            "last_update": "N/A",
            "estimated_delivery": "Contact Carrier Directly",
            "delay_reason": "No updates from carrier",
        }
    result = DELIVERY_DATA.get(tracking_number,default_response)
    # it measns result of tracking_number = tracking number 
    result["tracking_number"]=tracking_number
    result["carrier"]=carrier
    return result