from django.conf import settings
from django.db import models

from orders.models import Order


class Conversation(models.Model):
    company = models.ForeignKey(
        "accounts.Company",
        on_delete=models.CASCADE,
        related_name="conversations",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="conversations",
    )
    order = models.ForeignKey(
        Order,
        on_delete=models.CASCADE,
        related_name="conversations",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "order"],
                name="uniq_conversation_user_order",
            ),
        ]

    def __str__(self):
        return (
            f"Conversation #{self.pk} - {self.user.username} / "
            f"Order #{self.order.pk}"
        )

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
        ("user", "User"),
        ("agent", "Agent"),
    ]
    conversation = models.ForeignKey(
        Conversation,
        on_delete=models.CASCADE,
        related_name="messages",
    )
    role = models.CharField(max_length=20, choices=ROLE_CHOICES)
    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.role}: {self.content[:50]}"


class AgentLog(models.Model):
    EVENT_CHOICES = [
        ("support", "Support Agent"),
        ("tool_call", "Tool Call"),
        ("tool_result", "Tool Result"),
        ("manager", "Manager Agent"),
        ("risk", "Risk Agent"),
        ("final", "Final Reply"),
    ]
    conversation = models.ForeignKey(
        Conversation,
        on_delete=models.CASCADE,
        related_name="agentlogs",
    )
    event_type = models.TextField(max_length=20, choices=EVENT_CHOICES)
    message = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"[{self.event_type}] - {self.message[:40]}"
