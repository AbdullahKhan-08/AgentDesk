from django.shortcuts import render,get_object_or_404
from .models import Order,RefundRequest
from django.contrib.auth.decorators import login_required


# Create your views here.
@login_required
def orders_list(request):
    # it means that show only that orders which is requested by logged in user.
    orders = Order.objects.filter(user=request.user) # used for logged in user. 
    context = {
        'orders': orders
    }
    return render(request, 'orders_list.html',context)
    
def order_detail(request,id):
    order = get_object_or_404(Order,id=id)
    # get refund history fo this history.
    refunds= RefundRequest.objects.filter(order=order)
    context = {
        'order':order,
        'refunds':refunds
    }
    return render(request,"order_detail.html",context)


