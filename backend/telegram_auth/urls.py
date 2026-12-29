from django.urls import path

from telegram_auth.views import (
    AuthMethodsView,
    DevAuthView,
    LogoutView,
    RefreshView,
    TelegramAuthView,
)

app_name = "telegram_auth"

urlpatterns = [
    path("methods", AuthMethodsView.as_view(), name="methods"),
    path("telegram", TelegramAuthView.as_view(), name="telegram"),
    path("dev", DevAuthView.as_view(), name="dev"),
    path("refresh", RefreshView.as_view(), name="refresh"),
    path("logout", LogoutView.as_view(), name="logout"),
]
