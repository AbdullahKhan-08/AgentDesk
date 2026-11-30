from django.urls import path

from support import policy_views

from . import views

urlpatterns = [
    path("login/", views.RoleBasedLoginView.as_view(), name="login"),
    path("no-company/", views.no_company, name="no_company"),
    path("company/", views.company_dashboard, name="company_dashboard"),
    path(
        "company/policy-documents/",
        policy_views.policy_documents,
        name="policy_documents",
    ),
    path(
        "company/policy-documents/<int:pk>/delete/",
        policy_views.policy_document_delete,
        name="policy_document_delete",
    ),
]
