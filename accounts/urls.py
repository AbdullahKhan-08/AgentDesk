from django.urls import path

from . import views

urlpatterns = [
    path("login/", views.RoleBasedLoginView.as_view(), name="login"),
    path("no-company/", views.no_company, name="no_company"),
    path("company/", views.company_dashboard, name="company_dashboard"),
]
