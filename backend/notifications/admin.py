"""Django admin for customer bot events (read-only diagnostics)."""

from django.contrib import admin
from django.http import HttpRequest

from notifications.models import CustomerBotEvent


@admin.register(CustomerBotEvent)
class CustomerBotEventAdmin(admin.ModelAdmin):
    list_display = (
        "kind",
        "status",
        "shop",
        "customer",
        "telegram_name",
        "telegram_username",
        "sale_number",
        "created_at",
    )
    list_filter = ("kind", "status")
    search_fields = ("telegram_username", "telegram_name", "sale_number", "customer__name")
    readonly_fields = (
        "shop",
        "customer",
        "sale",
        "kind",
        "status",
        "telegram_id",
        "telegram_username",
        "telegram_name",
        "sale_number",
        "message",
        "error",
        "created_at",
        "updated_at",
    )
    ordering = ("-created_at",)

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_change_permission(
        self,
        request: HttpRequest,
        obj: CustomerBotEvent | None = None,
    ) -> bool:
        return False

    def has_delete_permission(
        self,
        request: HttpRequest,
        obj: CustomerBotEvent | None = None,
    ) -> bool:
        return False
