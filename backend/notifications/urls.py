from django.urls import path

from notifications.views import CustomerBotEventsView, CustomerBotLinkView

app_name = "notifications"

urlpatterns = [
    path("customer-bot/link", CustomerBotLinkView.as_view(), name="customer-bot-link"),
    path("customer-bot/events", CustomerBotEventsView.as_view(), name="customer-bot-events"),
]
