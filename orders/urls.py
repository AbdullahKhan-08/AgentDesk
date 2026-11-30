from django.urls import path

from . import views

urlpatterns = [
    path("", views.orders_list, name="orders_list"),
    path("policies/", views.customer_policies, name="customer_policies"),
    path(
        "policies/<int:pk>/",
        views.customer_policy_file,
        name="customer_policy_file",
    ),
    path("<int:id>/", views.order_detail, name="order_detail"),
    path(
        "<int:id>/refunds/",
        views.order_refunds_api,
        name="order_refunds_api",
    ),
]
