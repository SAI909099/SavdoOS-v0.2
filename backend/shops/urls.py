from django.urls import path

from shops.views import ShopView

app_name = "shops"

urlpatterns = [
    path("shop", ShopView.as_view(), name="shop"),
]
