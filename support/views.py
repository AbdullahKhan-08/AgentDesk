from django.shortcuts import render,get_object_or_404
from orders.models import Order
from support.models import Conversation,Message
import json
from django.http import JsonResponse 
import time
from .agents import run_support_agent
# Create your views here.

def chat(request,order_id):
    if request.method == "POST":
        data = json.loads(request.body)
        user_message = data.get("message")
        
        if not user_message:
            return JsonResponse({"error": "Empty message"}, status=400)
        order = get_object_or_404(Order,id=order_id, user=request.user)
        conversation, created = Conversation.objects.get_or_create(user=request.user,order=order)
        Message.objects.create(conversation=conversation, role="user",content=user_message)
        # send user message and converstation to LLM
        reply = run_support_agent(user_message, conversation.pk, order.pk, request.user.id )
        
        # storing the LLM reply  
        Message.objects.create(conversation=conversation, role="agent",content=reply)
        
        # time.sleep(2) # for message delay in the chat box
        return JsonResponse({"reply": reply})
    return JsonResponse({"error": "POST required"}, status=405)