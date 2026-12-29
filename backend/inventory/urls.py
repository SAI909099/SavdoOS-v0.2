from django.urls import path

from inventory.views import (
    AdjustmentCreateView,
    LowStockView,
    PurchaseDetailView,
    PurchasePaymentsView,
    PurchasesView,
    StockMovementsView,
    StockView,
)

app_name = "inventory"

urlpatterns = [
    path("stock", StockView.as_view(), name="stock"),
    path("stock/movements", StockMovementsView.as_view(), name="stock-movements"),
    path("stock/low", LowStockView.as_view(), name="stock-low"),
    path("stock/adjustments", AdjustmentCreateView.as_view(), name="stock-adjustments"),
    path("purchases", PurchasesView.as_view(), name="purchases"),
    path(
        "purchases/<uuid:purchase_id>/payments",
        PurchasePaymentsView.as_view(),
        name="purchase-payments",
    ),
    path("purchases/<uuid:purchase_id>", PurchaseDetailView.as_view(), name="purchase-detail"),
]
