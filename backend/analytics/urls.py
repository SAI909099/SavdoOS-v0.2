from django.urls import path

from analytics.views import (
    AnalyticsDebtsView,
    AnalyticsExportView,
    AnalyticsSalesView,
    AnalyticsSummaryView,
    StockValueView,
    TopProductsView,
)

app_name = "analytics"

urlpatterns = [
    path("analytics/summary", AnalyticsSummaryView.as_view(), name="summary"),
    path("analytics/debts", AnalyticsDebtsView.as_view(), name="debts"),
    path("analytics/top-products", TopProductsView.as_view(), name="top-products"),
    path("analytics/sales", AnalyticsSalesView.as_view(), name="sales"),
    path("analytics/stock-value", StockValueView.as_view(), name="stock-value"),
    path("analytics/export.xlsx", AnalyticsExportView.as_view(), name="export"),
]
