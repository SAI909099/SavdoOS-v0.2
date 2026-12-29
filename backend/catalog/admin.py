"""Django admin for catalog inspection."""

from typing import Any, ClassVar

from django.contrib import admin

from catalog.models import (
    Category,
    PackCompositionLine,
    PackTemplate,
    Product,
    ProductPriceTier,
    ProductVariant,
    Supplier,
)


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "shop", "created_at")
    search_fields = ("name", "shop__name")
    readonly_fields = ("created_at", "updated_at")


@admin.register(Supplier)
class SupplierAdmin(admin.ModelAdmin):
    list_display = ("name", "phone", "shop", "created_at")
    search_fields = ("name", "phone", "shop__name")
    readonly_fields = ("created_at", "updated_at")


class ProductPriceTierInline(admin.TabularInline):
    model = ProductPriceTier
    extra = 0
    readonly_fields = ("created_at", "updated_at")


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "shop",
        "sku",
        "barcode",
        "retail_price",
        "wholesale_price",
        "cost_price",
        "min_stock",
        "is_archived",
    )
    list_filter = ("is_archived", "shop", "category")
    search_fields = ("name", "sku", "barcode")
    readonly_fields = ("created_at", "updated_at")
    inlines: ClassVar[list[Any]] = [ProductPriceTierInline]


class PackCompositionLineInline(admin.TabularInline):
    model = PackCompositionLine
    extra = 0
    readonly_fields = ("created_at", "updated_at")

    def has_add_permission(self, request: Any, obj: PackTemplate | None = None) -> bool:
        return super().has_add_permission(request, obj) and not (obj and obj.is_locked)

    def has_change_permission(self, request: Any, obj: PackTemplate | None = None) -> bool:
        return super().has_change_permission(request, obj) and not (obj and obj.is_locked)

    def has_delete_permission(self, request: Any, obj: PackTemplate | None = None) -> bool:
        return super().has_delete_permission(request, obj) and not (obj and obj.is_locked)


@admin.register(ProductVariant)
class ProductVariantAdmin(admin.ModelAdmin):
    list_display = ("product", "color", "sku", "barcode", "shop", "is_archived")
    list_filter = ("is_archived", "shop")
    search_fields = ("product__name", "color", "sku", "barcode")
    readonly_fields = ("created_at", "updated_at")


@admin.register(PackTemplate)
class PackTemplateAdmin(admin.ModelAdmin):
    list_display = ("name", "variant", "shop", "is_locked")
    list_filter = ("is_locked", "shop")
    search_fields = ("name", "variant__color", "variant__product__name")
    readonly_fields = ("created_at", "updated_at")
    inlines: ClassVar[list[Any]] = [PackCompositionLineInline]

    def get_readonly_fields(self, request: Any, obj: PackTemplate | None = None) -> tuple[str, ...]:
        fields = tuple(super().get_readonly_fields(request, obj))
        if obj and obj.is_locked:
            return (*fields, "name", "variant", "shop", "is_locked")
        return fields

    def has_delete_permission(
        self,
        request: Any,
        obj: PackTemplate | None = None,
    ) -> bool:
        return super().has_delete_permission(request, obj) and not (obj and obj.is_locked)

    def get_actions(self, request: Any) -> dict[str, Any]:  # type: ignore[override]
        actions = super().get_actions(request)
        actions.pop("delete_selected", None)
        return actions
