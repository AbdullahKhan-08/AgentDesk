from django.conf import settings
from django.db import models
from django.db.models.functions import Lower

DEFAULT_AGENT_NAME = "Support Assistant"


class Company(models.Model):
    name = models.CharField(max_length=255)
    display_name = models.CharField(max_length=255, blank=True)
    agent_name = models.CharField(max_length=255, blank=True)
    profile_locked = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = "companies"
        constraints = [
            models.UniqueConstraint(
                Lower("name"),
                name="uniq_company_name_ci",
            ),
        ]

    def __str__(self) -> str:
        return self.name

    @property
    def shown_name(self) -> str:
        """Customer-facing company name (display_name or internal name)."""
        value = (self.display_name or "").strip()
        return value or self.name

    @property
    def shown_agent_name(self) -> str:
        """Customer-facing support agent name."""
        value = (self.agent_name or "").strip()
        return value or DEFAULT_AGENT_NAME

    def needs_display_name(self) -> bool:
        """True when display_name is empty or still equal to internal name."""
        display = (self.display_name or "").strip()
        if not display:
            return True
        return display.casefold() == (self.name or "").strip().casefold()

    def needs_agent_name(self) -> bool:
        return not (self.agent_name or "").strip()


class UserProfile(models.Model):
    ROLE_CUSTOMER = "customer"
    ROLE_COMPANY_ADMIN = "company_admin"
    ROLE_CHOICES = [
        (ROLE_CUSTOMER, "Customer"),
        (ROLE_COMPANY_ADMIN, "Company Admin"),
    ]

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="userprofile",
    )
    company = models.ForeignKey(
        Company,
        on_delete=models.CASCADE,
        related_name="user_profiles",
    )
    role = models.CharField(max_length=32, choices=ROLE_CHOICES)

    def __str__(self) -> str:
        return f"{self.user.username} ({self.role})"

    @property
    def is_customer(self) -> bool:
        return self.role == self.ROLE_CUSTOMER

    @property
    def is_company_admin(self) -> bool:
        return self.role == self.ROLE_COMPANY_ADMIN
