from django.conf import settings
from django.db import models
from django.db.models.functions import Lower


class Company(models.Model):
    name = models.CharField(max_length=255)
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
