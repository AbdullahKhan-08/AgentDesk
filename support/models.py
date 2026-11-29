from django.db import models
from django.contrib.auth.models import User
from orders.models import Order

# Create your models here.

class Conversation(models.Model):
    user = models.ForeignKey(User,on_delete=models.CASCADE,related_name='conversations')
    order= models.ForeignKey(Order,on_delete=models.CASCADE,related_name='conversations')
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Converstaion #{self.pk} - {self.user.username} / Order #{self.order.pk}"
    @property
    def manager_involved(self):
        return self.agentlogs.filter(event_type="manager").exists()

    @property
    def risk_assessed(self):
        return self.agentlogs.filter(event_type="risk").exists()

    @property
    def latest_refund(self):
        return self.order.refund_request.order_by("-created_at").first()

class Message(models.Model):
    ROLE_CHOICES = [
        ("user","User"),
        ("agent","Agent"),
    ]
    conversation = models.ForeignKey(Conversation,on_delete=models.CASCADE,related_name='messages')
    role = models.CharField(max_length=20,choices=ROLE_CHOICES)
    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    
    def __str__(self):
        return f"{self.role}: {self.content[:50]}" # role means who is telling  and content is the message.
    # :50 means that is the message is too long it will cut ir off to 50 characters only
    
class AgentLog(models.Model):
    EVENT_CHOICES = [
        ("support","Support Agent"),
        ("tool_call","Tool Call"),
        ("tool_result","Tool Result"),
        ("manager","Manager Agent"),
        ("risk","Risk Agent"),
        ("final","Final Reply"),
    ]
    conversation = models.ForeignKey(Conversation,on_delete=models.CASCADE, related_name='agentlogs')
    # event type is an ai agent thinking process.
    event_type =models.TextField(max_length=20,choices=EVENT_CHOICES)
    message = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    
    def __str__(self):
        return f"[{self.event_type}] - {self.message[:40]}"
    