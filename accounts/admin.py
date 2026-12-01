from django.contrib import admin

from .models import Company, UserProfile


@admin.register(Company)
class CompanyAdmin(admin.ModelAdmin):
    list_display = [
        "name",
        "display_name",
        "agent_name",
        "profile_locked",
        "created_at",
    ]
    search_fields = ["name", "display_name", "agent_name"]
    list_filter = ["profile_locked"]


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ["user", "company", "role"]
    list_filter = ["role", "company"]
    search_fields = ["user__username", "user__email", "company__name"]
