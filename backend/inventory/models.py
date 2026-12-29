"""Inventory: stock balances, the append-only movement ledger and purchases.

Contracts: BR-INV-01..10, docs/DATABASE.md §2 (Inventory). Every stock change writes
exactly one movement row in the same transaction as the balance update.
"""

from decimal import Decimal
from typing import Any, ClassVar

from django.conf import settings
from django.db import models
from django.db.models import F, Q
from django.utils import timezone

from core.models import AppendOnlyError, TimeStampedModel

ADJUSTMENT_REASON_CODES: tuple[str, ...] = (
    "damage",
    "loss",
    "found",
    "recount",
    "expired",
    "other",
)


class StockBalance(TimeStampedModel):
    """Current quantity per location, product and (when present) pack composition."""

    shop = models.ForeignKey("shops.Shop", on_delete=models.CASCADE, related_name="stock_balances")
    location = models.ForeignKey(
        "shops.Location",
        on_delete=models.PROTECT,
        related_name="balances",
    )
    product = models.ForeignKey(
        "catalog.Product",
        on_delete=models.PROTECT,
        related_name="balances",
    )
    variant = models.ForeignKey(
        "catalog.ProductVariant",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="balances",
    )
    pack_template = models.ForeignKey(
        "catalog.PackTemplate",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="balances",
    )
    quantity = models.DecimalField(max_digits=14, decimal_places=3, default=Decimal("0"))

    class Meta:
        db_table = "stock_balances"
        ordering = ("product__name", "id")
        verbose_name = "Ombor qoldig'i"
        verbose_name_plural = "Ombor qoldiqlari"
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=["location", "product"],
                condition=Q(variant__isnull=True, pack_template__isnull=True),
                name="uq_stock_balances_location_product_legacy",
            ),
            models.UniqueConstraint(
                fields=["location", "product", "variant", "pack_template"],
                condition=Q(variant__isnull=False, pack_template__isnull=False),
                name="uq_stock_balances_location_pack",
            ),
            models.CheckConstraint(
                condition=Q(variant__isnull=True, pack_template__isnull=True)
                | Q(variant__isnull=False, pack_template__isnull=False),
                name="ck_stock_balance_variant_template_pair",
            ),
            models.CheckConstraint(
                condition=Q(quantity__gte=0),
                name="ck_stock_balances_quantity_non_negative",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=["shop", "product"], name="ix_stock_balances_shop_product"),
        ]

    def __str__(self) -> str:
        return f"{self.product_id}: {self.quantity}"


class StockMovement(TimeStampedModel):
    """Append-only stock ledger row (BR-INV-01..03)."""

    class MovementType(models.TextChoices):
        INITIAL = "initial", "Initial"
        PURCHASE = "purchase", "Purchase"
        SALE = "sale", "Sale"
        RETURN = "return", "Return"
        ADJUSTMENT = "adjustment", "Adjustment"

    shop = models.ForeignKey("shops.Shop", on_delete=models.CASCADE, related_name="stock_movements")
    location = models.ForeignKey(
        "shops.Location",
        on_delete=models.PROTECT,
        related_name="movements",
    )
    product = models.ForeignKey(
        "catalog.Product",
        on_delete=models.PROTECT,
        related_name="movements",
    )
    variant = models.ForeignKey(
        "catalog.ProductVariant",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="movements",
    )
    pack_template = models.ForeignKey(
        "catalog.PackTemplate",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="movements",
    )
    composition_snapshot = models.JSONField(default=list, blank=True)
    quantity_delta = models.DecimalField(max_digits=14, decimal_places=3)
    movement_type = models.CharField(max_length=20, choices=MovementType.choices)
    reason_code = models.CharField(max_length=20, blank=True, default="")
    reference_type = models.CharField(max_length=50, blank=True, default="")
    reference_id = models.UUIDField(null=True, blank=True)
    unit_cost = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    note = models.TextField(blank=True, default="")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="stock_movements",
    )

    class Meta:
        db_table = "stock_movements"
        ordering = ("-created_at", "-id")
        verbose_name = "Ombor harakati"
        verbose_name_plural = "Ombor harakatlari"
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=~Q(quantity_delta=0),
                name="ck_stock_movements_delta_non_zero",
            ),
            models.CheckConstraint(
                condition=Q(
                    movement_type__in=["initial", "purchase", "sale", "return", "adjustment"]
                ),
                name="ck_stock_movements_type",
            ),
            models.CheckConstraint(
                condition=~Q(movement_type="adjustment")
                | Q(reason_code__in=["damage", "loss", "found", "recount", "expired", "other"]),
                name="ck_stock_movements_adjustment_reason",
            ),
            models.CheckConstraint(
                condition=Q(variant__isnull=True, pack_template__isnull=True)
                | Q(variant__isnull=False, pack_template__isnull=False),
                name="ck_stock_movement_variant_template_pair",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(
                fields=["shop", "product", "-created_at"],
                name="ix_movements_shop_product_ts",
            ),
            models.Index(
                fields=["shop", "reference_type", "reference_id"],
                name="ix_movements_reference",
            ),
        ]

    def save(self, *args: Any, **kwargs: Any) -> None:
        if not self._state.adding:
            raise AppendOnlyError("stock_movements are append-only (BR-INV-03)")
        super().save(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> tuple[int, dict[str, int]]:
        raise AppendOnlyError("stock_movements are append-only (BR-INV-03)")

    def __str__(self) -> str:
        return f"{self.movement_type} {self.quantity_delta} {self.product_id}"


class Purchase(TimeStampedModel):
    """Goods received from a supplier."""

    shop = models.ForeignKey("shops.Shop", on_delete=models.CASCADE, related_name="purchases")
    number = models.CharField(max_length=50)
    supplier = models.ForeignKey(
        "catalog.Supplier",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="purchases",
    )
    total_amount = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0"))
    paid_amount = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0"))
    note = models.TextField(blank=True, default="")
    cost_updated = models.BooleanField(default=False)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="purchases",
    )

    class Meta:
        db_table = "purchases"
        ordering = ("-created_at", "-id")
        verbose_name = "Xarid"
        verbose_name_plural = "Xaridlar"
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=["shop", "number"],
                name="uq_purchases_shop_number",
            ),
            models.CheckConstraint(
                condition=Q(total_amount__gte=0),
                name="ck_purchases_total_non_negative",
            ),
            models.CheckConstraint(
                condition=Q(paid_amount__gte=0),
                name="ck_purchases_paid_non_negative",
            ),
            models.CheckConstraint(
                condition=Q(paid_amount__lte=F("total_amount")),
                name="ck_purchases_paid_lte_total",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=["shop", "-created_at"], name="ix_purchases_shop_created"),
        ]

    def __str__(self) -> str:
        return self.number

    @property
    def outstanding(self) -> Decimal:
        return (self.total_amount - self.paid_amount).quantize(Decimal("0.01"))


class PurchaseItem(TimeStampedModel):
    purchase = models.ForeignKey(Purchase, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey(
        "catalog.Product",
        on_delete=models.PROTECT,
        related_name="purchase_items",
    )
    variant = models.ForeignKey(
        "catalog.ProductVariant",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="purchase_items",
    )
    pack_template = models.ForeignKey(
        "catalog.PackTemplate",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="purchase_items",
    )
    product_name = models.CharField(max_length=200, default="")
    pack_size = models.PositiveIntegerField(default=1)
    composition_snapshot = models.JSONField(default=list, blank=True)
    quantity = models.DecimalField(max_digits=14, decimal_places=3)
    unit_cost = models.DecimalField(max_digits=14, decimal_places=2)

    class Meta:
        db_table = "purchase_items"
        ordering = ("created_at", "id")
        verbose_name = "Xarid qatori"
        verbose_name_plural = "Xarid qatorlari"
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=Q(quantity__gt=0),
                name="ck_purchase_items_quantity_positive",
            ),
            models.CheckConstraint(
                condition=Q(unit_cost__gte=0),
                name="ck_purchase_items_unit_cost_non_negative",
            ),
            models.CheckConstraint(
                condition=Q(pack_size__gte=1),
                name="ck_purchase_items_pack_size_gte_1",
            ),
            models.CheckConstraint(
                condition=Q(variant__isnull=True, pack_template__isnull=True)
                | Q(variant__isnull=False, pack_template__isnull=False),
                name="ck_purchase_item_variant_template_pair",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.product_id} x {self.quantity}"


class PurchasePayment(TimeStampedModel):
    """Append-only money-out record against a purchase."""

    class Method(models.TextChoices):
        CASH = "cash", "Naqd"
        CARD = "card", "Karta"
        TRANSFER = "transfer", "O'tkazma"

    shop = models.ForeignKey(
        "shops.Shop",
        on_delete=models.CASCADE,
        related_name="purchase_payments",
    )
    purchase = models.ForeignKey(
        Purchase,
        on_delete=models.PROTECT,
        related_name="payments",
    )
    operation_id = models.UUIDField()
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    method = models.CharField(max_length=10, choices=Method.choices)
    paid_at = models.DateTimeField(default=timezone.now)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="purchase_payments",
    )

    class Meta:
        db_table = "purchase_payments"
        ordering = ("created_at", "id")
        verbose_name = "Xarid to'lovi"
        verbose_name_plural = "Xarid to'lovlari"
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=["shop", "operation_id"],
                name="uq_purchase_payments_shop_operation",
            ),
            models.CheckConstraint(
                condition=Q(amount__gt=0),
                name="ck_purchase_payments_amount_positive",
            ),
            models.CheckConstraint(
                condition=Q(method__in=["cash", "card", "transfer"]),
                name="ck_purchase_payments_method",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=["shop", "purchase"], name="ix_purchpay_shop_purchase"),
            models.Index(fields=["shop", "created_at"], name="ix_purchpay_shop_created"),
        ]

    def save(self, *args: Any, **kwargs: Any) -> None:
        if not self._state.adding:
            raise AppendOnlyError("purchase_payments are append-only")
        super().save(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> tuple[int, dict[str, int]]:
        raise AppendOnlyError("purchase_payments cannot be deleted")

    def __str__(self) -> str:
        return f"{self.method} {self.amount}"
