from django.urls import path

from . import views

urlpatterns = [
    path("chat/<int:order_id>/", views.chat, name="chat"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path(
        "dashboard/analytics/",
        views.analytics,
        name="analytics",
    ),
    path(
        "dashboard/refund-statuses/",
        views.dashboard_refund_statuses,
        name="dashboard_refund_statuses",
    ),
    path(
        "dashboard/stream/company/",
        views.company_stream,
        name="company_stream",
    ),
    path(
        "dashboard/<int:conversation_id>/",
        views.conversation_detail,
        name="conversation_detail",
    ),
    path(
        "dashboard/stream/<int:conversation_id>/",
        views.conversation_stream,
        name="conversation_stream",
    ),
]
 