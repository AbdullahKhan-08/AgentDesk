from functools import wraps

from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render

from .helpers import NoCompanyLinked, get_company
from .models import UserProfile


def company_required(view_func):
    """Require login and a linked company profile."""

    @login_required
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if request.user.is_superuser:
            return redirect("admin:index")
        try:
            request.company = get_company(request)
        except NoCompanyLinked:
            return render(
                request,
                "accounts/no_company.html",
                status=403,
            )
        return view_func(request, *args, **kwargs)

    return _wrapped


def company_admin_required(view_func):
    """Require a Company Admin profile for the company admin area."""

    @company_required
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        profile = request.user.userprofile
        if profile.role != UserProfile.ROLE_COMPANY_ADMIN:
            return redirect("orders_list")
        return view_func(request, *args, **kwargs)

    return _wrapped


def customer_required(view_func):
    """Require a Customer profile for customer order and chat pages."""

    @company_required
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        profile = request.user.userprofile
        if profile.role != UserProfile.ROLE_CUSTOMER:
            return redirect("company_dashboard")
        return view_func(request, *args, **kwargs)

    return _wrapped
