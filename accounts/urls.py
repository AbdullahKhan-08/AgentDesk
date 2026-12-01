from django.urls import path

from orders import import_views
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
        "company/policy-documents/profile/",
        policy_views.company_profile_save,
        name="company_profile_save",
    ),
    path(
        "company/policy-documents/profile/reset/",
        policy_views.company_profile_reset,
        name="company_profile_reset",
    ),
    path(
        "company/policy-documents/<int:pk>/delete/",
        policy_views.policy_document_delete,
        name="policy_document_delete",
    ),
    path("company/import-data/", import_views.import_data, name="import_data"),
    path(
        "company/import-data/sample/<str:kind>/",
        import_views.download_sample_csv,
        name="download_sample_csv",
    ),
]
