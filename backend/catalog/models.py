"""Catalog: categories, suppliers, products and wholesale price tiers.

Schema follows docs/DATABASE.md §2 (Catalog) and docs/ERD.md: UUID pk + timestamps,
tenant column on every table, money NUMERIC(14,2), quantities NUMERIC(14,3), and
case-insensitive uniqueness enforced by DB constraints.
"""

from typing import ClassVar

from django.contrib.postgres.indexes import GinIndex
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower

from core.models import TimeStampedModel


class Category(TimeStampedModel):
    """Flat category per shop."""

    shop = models.ForeignKey("shops.Shop", on_delete=models.CASCADE, related_name="categories")
    name = models.CharField(max_length=100)

    class Meta:
        db_table = "categories"
        ordering = ("name", "id")
        verbose_name = "Kategoriya"
        verbose_name_plural = "Kategoriyalar"
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                Lower("name"),
                "shop",
                name="uq_categories_shop_name",
            ),
        ]

    def __str__(self) -> str:
        return self.name


class Supplier(TimeStampedModel):
    """Purchase counterparty."""

    shop = models.ForeignKey("shops.Shop", on_delete=models.CASCADE, related_name="suppliers")
    name = models.CharField(max_length=150)
    phone = models.CharField(max_length=20, blank=True, default="")

    class Meta:
        db_table = "suppliers"
        ordering = ("name", "id")
        verbose_name = "Yetkazib beruvchi"
        verbose_name_plural = "Yetkazib beruvchilar"
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                Lower("name"),
                "shop",
                name="uq_suppliers_shop_name",
            ),
        ]

    def __str__(self) -> str:
        return self.name


class Product(TimeStampedModel):
    """Sellable product with retail and wholesale pricing."""

    shop = models.ForeignKey("shops.Shop", on_delete=models.CASCADE, related_name="products")
    category = models.ForeignKey(
        Category,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="products",
    )
    name = models.CharField(max_length=200)
    sku = models.CharField(max_length=100, blank=True, default="")
    barcode = models.CharField(max_length=50, blank=True, default="")

    cost_price = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    retail_price = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    wholesale_price = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    min_stock = models.DecimalField(max_digits=14, decimal_places=3, default=0)
    # BR-MON-05: every quantity is in whole packs (pachka); pack_size describes how many
    # items are inside one pack (e.g. 10 items = 1 pachka).
    pack_size = models.PositiveIntegerField(default=1)

    image = models.ImageField(upload_to="products/", null=True, blank=True)
    is_archived = models.BooleanField(default=False)

    class Meta:
        db_table = "products"
        ordering = ("name", "id")
        verbose_name = "Mahsulot"
        verbose_name_plural = "Mahsulotlar"
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=Q(cost_price__gte=0),
                name="ck_products_cost_price_non_negative",
            ),
            models.CheckConstraint(
                condition=Q(retail_price__gte=0),
                name="ck_products_retail_price_non_negative",
            ),
            models.CheckConstraint(
                condition=Q(wholesale_price__gte=0),
                name="ck_products_wholesale_price_non_negative",
            ),
            models.CheckConstraint(
                condition=Q(min_stock__gte=0),
                name="ck_products_min_stock_non_negative",
            ),
            models.CheckConstraint(
                condition=Q(pack_size__gte=1),
                name="ck_products_pack_size_gte_1",
            ),
            models.UniqueConstraint(
                fields=["shop", "sku"],
                condition=~Q(sku=""),
                name="uq_products_shop_sku",
            ),
            models.UniqueConstraint(
                fields=["shop", "barcode"],
                condition=~Q(barcode=""),
                name="uq_products_shop_barcode",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=["shop", "is_archived"], name="ix_products_shop_archived"),
            GinIndex(fields=["name"], name="ix_products_name_trgm", opclasses=["gin_trgm_ops"]),
            GinIndex(fields=["sku"], name="ix_products_sku_trgm", opclasses=["gin_trgm_ops"]),
            GinIndex(
                fields=["barcode"],
                name="ix_products_barcode_trgm",
                opclasses=["gin_trgm_ops"],
            ),
        ]

    def __str__(self) -> str:
        return self.name


class ProductVariant(TimeStampedModel):
    """A color-level sellable identity belonging to one tenant's product."""

    shop = models.ForeignKey(
        "shops.Shop",
        on_delete=models.CASCADE,
        related_name="product_variants",
    )
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="variants")
    color = models.CharField(max_length=80)
    sku = models.CharField(max_length=100, blank=True, default="")
    barcode = models.CharField(max_length=50, blank=True, default="")
    is_archived = models.BooleanField(default=False)

    class Meta:
        db_table = "product_variants"
        ordering = ("color", "id")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                Lower("color"),
                "product",
                name="uq_variants_product_color",
            ),
            models.UniqueConstraint(
                fields=["shop", "sku"],
                condition=~Q(sku=""),
                name="uq_variants_shop_sku",
            ),
            models.UniqueConstraint(
                fields=["shop", "barcode"],
                condition=~Q(barcode=""),
                name="uq_variants_shop_barcode",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=["shop", "product"], name="ix_variants_shop_product"),
        ]

    def __str__(self) -> str:
        return f"{self.product.name} — {self.color}"


class PackTemplate(TimeStampedModel):
    """A named, versionable pack composition for one product variant."""

    shop = models.ForeignKey("shops.Shop", on_delete=models.CASCADE, related_name="pack_templates")
    variant = models.ForeignKey(
        ProductVariant,
        on_delete=models.PROTECT,
        related_name="pack_templates",
    )
    name = models.CharField(max_length=100)
    is_locked = models.BooleanField(default=False)

    class Meta:
        db_table = "pack_templates"
        ordering = ("name", "id")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                Lower("name"),
                "variant",
                name="uq_pack_templates_variant_name",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=["shop", "variant"], name="ix_pack_templates_shop_variant"),
        ]

    def __str__(self) -> str:
        return f"{self.variant} — {self.name}"


class PackCompositionLine(TimeStampedModel):
    """One EU shoe size and its number of pairs in a pack template."""

    shop = models.ForeignKey(
        "shops.Shop",
        on_delete=models.CASCADE,
        related_name="pack_composition_lines",
    )
    template = models.ForeignKey(
        PackTemplate,
        on_delete=models.CASCADE,
        related_name="composition",
    )
    size = models.PositiveSmallIntegerField()
    pairs = models.PositiveSmallIntegerField()

    class Meta:
        db_table = "pack_composition_lines"
        ordering = ("size", "id")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=["template", "size"],
                name="uq_pack_composition_template_size",
            ),
            models.CheckConstraint(
                condition=Q(size__gte=1),
                name="ck_pack_composition_size_positive",
            ),
            models.CheckConstraint(
                condition=Q(pairs__gte=1),
                name="ck_pack_composition_pairs_positive",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=["shop", "template"], name="ix_pack_lines_shop_template"),
        ]

    def __str__(self) -> str:
        return f"EU {self.size}: {self.pairs}"


class ProductPriceTier(TimeStampedModel):
    """Quantity breakpoint: highest tier with ``min_quantity <= line quantity`` wins."""

    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name="price_tiers",
    )
    min_quantity = models.PositiveIntegerField()
    price = models.DecimalField(max_digits=14, decimal_places=2)

    class Meta:
        db_table = "product_price_tiers"
        ordering = ("min_quantity", "id")
        verbose_name = "Ulgurji narx pog'onasi"
        verbose_name_plural = "Ulgurji narx pog'onalari"
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=["product", "min_quantity"],
                name="uq_price_tiers_product_min_quantity",
            ),
            models.CheckConstraint(
                condition=Q(min_quantity__gte=2),
                name="ck_price_tiers_min_quantity_gte_2",
            ),
            models.CheckConstraint(
                condition=Q(price__gte=0),
                name="ck_price_tiers_price_non_negative",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.product_id}: {self.min_quantity}+ @ {self.price}"
