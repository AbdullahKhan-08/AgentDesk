from django.core.exceptions import PermissionDenied

from .models import UserProfile


class NoCompanyLinked(PermissionDenied):
    """Raised when the logged-in user has no company profile."""


def get_company(request):
    """
    Return the company from the logged-in user's profile.

    Company always comes from the profile, never from a URL or form.
    """
    if not request.user.is_authenticated:
        raise NoCompanyLinked("Authentication required.")

    try:
        profile = request.user.userprofile
    except UserProfile.DoesNotExist as exc:
        raise NoCompanyLinked(
            "Your account is not linked to a company"
        ) from exc

    return profile.company


def for_company(queryset_or_model, company):
    """Only way views and tools should read company-scoped data."""
    if hasattr(queryset_or_model, "objects"):
        queryset = queryset_or_model.objects.all()
    else:
        queryset = queryset_or_model
    return queryset.filter(company=company)
