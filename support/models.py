from django.conf import settings
from django.db import models

from orders.models import Order


def policy_document_upload_to(instance: "PolicyDocument", filename: str) -> str:
    return f"policy_docs/company_{instance.company_id}/{filename}"


class PolicyDocument(models.Model):
    DOC_TYPE_REFUND = "Refund"
    DOC_TYPE_WARRANTY = "Warranty"
    DOC_TYPE_SHIPPING = "Shipping"
    DOC_TYPE_FAQ = "FAQ"
    DOC_TYPE_CHOICES = [
        (DOC_TYPE_REFUND, "Refund"),
        (DOC_TYPE_WARRANTY, "Warranty"),
        (DOC_TYPE_SHIPPING, "Shipping"),
        (DOC_TYPE_FAQ, "FAQ"),
    ]

    company = models.ForeignKey(
        "accounts.Company",
        on_delete=models.CASCADE,
        related_name="policy_documents",
    )
    doc_type = models.CharField(max_length=20, choices=DOC_TYPE_CHOICES)
    title = models.CharField(max_length=200)
    file = models.FileField(upload_to=policy_document_upload_to)
    file_hash = models.CharField(max_length=64)
    chunk_count = models.PositiveIntegerField(default=0)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["company", "file_hash"],
                name="uniq_policy_document_company_file_hash",
            ),
        ]
        ordering = ["-uploaded_at"]

    def __str__(self) -> str:
        return f"{self.title} ({self.doc_type})"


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
            f"Order {self.order.order_number}"
        )

    @property
    def manager_involved(self):
        return self.agentlogs.filter(event_type="manager").exists()

    @property
    def risk_assessed(self):
        return self.agentlogs.filter(event_type="risk").exists()

    @property
    def needs_attention(self):
        """True when a Human Handoff was logged for this conversation."""
        return self.agentlogs.filter(event_type="human_handoff").exists()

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
        ("human_handoff", "Human Handoff"),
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
