from django.urls import path

from customers.views import (
    CustomerBalanceView,
    CustomerDetailView,
    CustomerPaymentsView,
    CustomerSalesView,
    CustomersView,
    DebtorsView,
)

app_name = "customers"

urlpatterns = [
    path("customers", CustomersView.as_view(), name="customers"),
    path("customers/debtors", DebtorsView.as_view(), name="customer-debtors"),
    path("customers/<uuid:customer_id>", CustomerDetailView.as_view(), name="customer-detail"),
    path(
        "customers/<uuid:customer_id>/balance",
        CustomerBalanceView.as_view(),
        name="customer-balance",
    ),
    path(
        "customers/<uuid:customer_id>/sales",
        CustomerSalesView.as_view(),
        name="customer-sales",
    ),
    path(
        "customers/<uuid:customer_id>/payments",
        CustomerPaymentsView.as_view(),
        name="customer-payments",
    ),
]
