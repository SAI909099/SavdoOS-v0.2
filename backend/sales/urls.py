from django.urls import path

from sales.views import (
    PaymentReverseView,
    PaymentsView,
    SaleDetailView,
    SalePaymentsView,
    SaleReceiptView,
    SalesByCustomerView,
    SalesView,
)

app_name = "sales"

urlpatterns = [
    path("sales", SalesView.as_view(), name="sales"),
    path("sales/by-customer", SalesByCustomerView.as_view(), name="sales-by-customer"),
    path("sales/<uuid:sale_id>", SaleDetailView.as_view(), name="sale-detail"),
    path(
        "sales/<uuid:sale_id>/payments",
        SalePaymentsView.as_view(),
        name="sale-payments",
    ),
    path("sales/<uuid:sale_id>/receipt", SaleReceiptView.as_view(), name="sale-receipt"),
    path("payments", PaymentsView.as_view(), name="payments"),
    path(
        "payments/<uuid:payment_id>/reverse",
        PaymentReverseView.as_view(),
        name="payment-reverse",
    ),
]
