"""Django admin for financial inspection. Sales and payments are read-only."""

from typing import Any, ClassVar

from django.contrib import admin

from sales.models import Payment, Sale, SaleItem


class SaleItemInline(admin.TabularInline):
    model = SaleItem
    extra = 0
    readonly_fields = (
        "product",
        "product_name",
        "unit_name",
        "quantity",
        "unit_price",
        "unit_cost",
        "pricing_mode",
        "gross_amount",
        "discount_type",
        "discount_value",
        "discount_amount",
        "line_total",
        "returned_quantity",
        "created_at",
        "updated_at",
    )

    def has_add_permission(self, request: object, obj: object = None) -> bool:
        return False

    def has_change_permission(self, request: object, obj: object = None) -> bool:
        return False

    def has_delete_permission(self, request: object, obj: object = None) -> bool:
        return False


@admin.register(Sale)
class SaleAdmin(admin.ModelAdmin):
    list_display = (
        "number",
        "shop",
        "customer",
        "status",
        "total_amount",
        "paid_amount",
        "outstanding",
        "created_at",
    )
    list_filter = ("status", "sale_type")
    search_fields = ("number", "customer__name", "customer__phone")
    readonly_fields = (
        "shop",
        "customer",
        "number",
        "operation_id",
        "sale_type",
        "status",
        "subtotal",
        "line_discount_amount",
        "sale_discount_type",
        "sale_discount_value",
        "sale_discount_amount",
        "total_amount",
        "paid_amount",
        "refunded_amount",
        "note",
        "created_by",
        "created_at",
        "updated_at",
    )
    inlines: ClassVar[list[Any]] = [SaleItemInline]

    def has_add_permission(self, request: object) -> bool:
        return False

    def has_change_permission(self, request: object, obj: object = None) -> bool:
        return False

    def has_delete_permission(self, request: object, obj: object = None) -> bool:
        return False


@admin.register(SaleItem)
class SaleItemAdmin(admin.ModelAdmin):
    list_display = (
        "product_name",
        "sale",
        "quantity",
        "unit_price",
        "pricing_mode",
        "line_total",
    )
    search_fields = ("product_name", "sale__number")
    readonly_fields = (
        "sale",
        "product",
        "product_name",
        "unit_name",
        "quantity",
        "unit_price",
        "unit_cost",
        "pricing_mode",
        "gross_amount",
        "discount_type",
        "discount_value",
        "discount_amount",
        "line_total",
        "returned_quantity",
        "created_at",
        "updated_at",
    )

    def has_add_permission(self, request: object) -> bool:
        return False

    def has_change_permission(self, request: object, obj: object = None) -> bool:
        return False

    def has_delete_permission(self, request: object, obj: object = None) -> bool:
        return False


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = (
        "sale",
        "method",
        "amount",
        "is_reversal",
        "reversal_of",
        "paid_at",
        "shop",
    )
    list_filter = ("method",)
    search_fields = ("sale__number",)
    readonly_fields = (
        "shop",
        "sale",
        "operation_id",
        "amount",
        "method",
        "paid_at",
        "reversal_of",
        "reason",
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
