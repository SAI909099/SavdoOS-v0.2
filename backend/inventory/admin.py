"""Django admin for inventory inspection. Financial rows are read-only."""

from typing import Any, ClassVar

from django.contrib import admin

from inventory.models import Purchase, PurchaseItem, PurchasePayment, StockBalance, StockMovement


@admin.register(StockBalance)
class StockBalanceAdmin(admin.ModelAdmin):
    list_display = ("product", "location", "quantity", "shop")
    search_fields = ("product__name", "location__name")
    readonly_fields = ("created_at", "updated_at")


@admin.register(StockMovement)
class StockMovementAdmin(admin.ModelAdmin):
    list_display = (
        "movement_type",
        "product",
        "quantity_delta",
        "reason_code",
        "reference_type",
        "created_at",
    )
    list_filter = ("movement_type", "reason_code")
    search_fields = ("product__name", "reference_type")
    readonly_fields = (
        "shop",
        "location",
        "product",
        "quantity_delta",
        "movement_type",
        "reason_code",
        "reference_type",
        "reference_id",
        "unit_cost",
        "note",
        "created_by",
        "created_at",
        "updated_at",
    )

    def has_add_permission(self, request: object) -> bool:
        return False

    def has_change_permission(self, request: object, obj: object = None) -> bool:
        return False

    def has_delete_permission(self, request: object, obj: object = None) -> bool:
        return False


class PurchaseItemInline(admin.TabularInline):
    model = PurchaseItem
    extra = 0
    readonly_fields = ("created_at", "updated_at")


@admin.register(Purchase)
class PurchaseAdmin(admin.ModelAdmin):
    list_display = (
        "number",
        "shop",
        "supplier",
        "total_amount",
        "paid_amount",
        "cost_updated",
        "created_at",
    )
    list_filter = ("cost_updated",)
    search_fields = ("number", "supplier__name")
    readonly_fields = ("created_at", "updated_at")
    inlines: ClassVar[list[Any]] = [PurchaseItemInline]


@admin.register(PurchasePayment)
class PurchasePaymentAdmin(admin.ModelAdmin):
    list_display = ("purchase", "amount", "method", "shop", "paid_at")
    list_filter = ("method",)
    search_fields = ("purchase__number", "purchase__supplier__name")
    readonly_fields = (
        "shop",
        "purchase",
        "operation_id",
        "amount",
        "method",
        "paid_at",
        "created_by",
        "created_at",
        "updated_at",
    )

    def has_add_permission(self, request: object) -> bool:
        return False

    def has_change_permission(self, request: object, obj: object = None) -> bool:
        return False

    def has_delete_permission(self, request: object, obj: object = None) -> bool:
        return False
