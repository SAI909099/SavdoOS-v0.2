"""Serializers for customer bot link and event feed."""

from html import unescape
from typing import Any

from django.utils.html import strip_tags
from rest_framework import serializers

from notifications.models import CustomerBotEvent


class CustomerBotLinkSerializer(serializers.Serializer[Any]):
    configured = serializers.BooleanField()
    username = serializers.CharField(allow_null=True)
    url = serializers.CharField(allow_null=True)
    linked_customers = serializers.IntegerField()


class CustomerBotEventSerializer(serializers.ModelSerializer[CustomerBotEvent]):
    customer_id = serializers.UUIDField(read_only=True, allow_null=True)
    sale_id = serializers.UUIDField(read_only=True, allow_null=True)
    customer_name = serializers.SerializerMethodField()
    message_preview = serializers.SerializerMethodField()

    class Meta:
        model = CustomerBotEvent
        fields = (
            "id",
            "kind",
            "status",
            "customer_id",
            "customer_name",
            "telegram_id",
            "telegram_username",
            "telegram_name",
            "sale_id",
            "sale_number",
            "message_preview",
            "error",
            "created_at",
        )

    def get_customer_name(self, obj: CustomerBotEvent) -> str | None:
        return obj.customer.name if obj.customer_id and obj.customer else None

    def get_message_preview(self, obj: CustomerBotEvent) -> str:
        text = (obj.message or "").strip()
        if obj.kind == CustomerBotEvent.Kind.RECEIPT:
            # Receipts are stored as Telegram HTML for delivery; show clean text
            # in the web API preview.
            text = unescape(strip_tags(text))
        if len(text) <= 160:
            return text
        return f"{text[:157]}..."
