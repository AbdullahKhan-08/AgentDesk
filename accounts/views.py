from django.contrib.auth.views import LoginView
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.csrf import ensure_csrf_cookie

from .decorators import company_admin_required
from .lockout import (
    clear_login_failures,
    is_locked_out,
    register_failed_login,
)
from .models import UserProfile


class RoleBasedLoginView(LoginView):
    template_name = "login.html"
    redirect_authenticated_user = True

    def post(self, request, *args, **kwargs):
        username = request.POST.get("username", "")
        if is_locked_out(username):
            form = self.get_form_class()(request)
            form.add_error(
                None,
                "Too many failed login attempts. Try again in 5 minutes.",
            )
            return self.render_to_response(self.get_context_data(form=form))
        return super().post(request, *args, **kwargs)

    def form_valid(self, form):
        clear_login_failures(form.cleaned_data.get("username", ""))
        return super().form_valid(form)

    def form_invalid(self, form):
        username = self.request.POST.get("username", "")
        if not is_locked_out(username):
            register_failed_login(username)
        if is_locked_out(username):
            form.add_error(
                None,
                "Too many failed login attempts. Try again in 5 minutes.",
            )
        return super().form_invalid(form)

    def get_success_url(self):
        user = self.request.user
        if user.is_superuser:
            return reverse("admin:index")

        try:
            profile = user.userprofile
        except UserProfile.DoesNotExist:
            return reverse("no_company")

        if profile.role == UserProfile.ROLE_COMPANY_ADMIN:
            return reverse("company_dashboard")
        return reverse("orders_list")


@ensure_csrf_cookie
def no_company(request):
    return render(request, "accounts/no_company.html", status=403)


@company_admin_required
def company_dashboard(request):
    return render(
        request,
        "accounts/company_dashboard.html",
        {"company": request.company},
    )
