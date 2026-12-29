"""Sales, immutable line snapshots and append-only payments.

Contracts: BR-SAL-01..09, BR-PAY-01..08, BR-TEN-01, docs/DATABASE.md section 2.
Sales and payments are financial records: corrections happen only through
reversals (M4) and returns/refunds (M5), never edits or deletes.
"""

from decimal import Decimal
from typing import Any, ClassVar

from django.conf import settings
from django.db import models
from django.db.models import F, Q
from django.utils import timezone

from core.models import AppendOnlyError, TimeStampedModel

ZERO = Decimal("0")
MONEY = Decimal("0.01")


class Sale(TimeStampedModel):
    """Sale header with server-computed totals and derived outstanding balance."""

    class SaleType(models.TextChoices):
        RETAIL = "retail", "Chakana"
        WHOLESALE = "wholesale", "Ulgurji"
        MIXED = "mixed", "Aralash"

    class Status(models.TextChoices):
        COMPLETED = "completed", "Yakunlangan"
        RETURNED_PARTIALLY = "returned_partially", "Qisman qaytarilgan"
        RETURNED = "returned", "Qaytarilgan"

    class DiscountType(models.TextChoices):
        NONE = "none", "Yo'q"
        AMOUNT = "amount", "Summa"
        PERCENT = "percent", "Foiz"

    shop = models.ForeignKey("shops.Shop", on_delete=models.CASCADE, related_name="sales")
    customer = models.ForeignKey(
        "customers.Customer",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="sales",
    )
    number = models.CharField(max_length=50)
    operation_id = models.UUIDField()
    sale_type = models.CharField(
        max_length=16,
        choices=SaleType.choices,
        default=SaleType.RETAIL,
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.COMPLETED,
    )

    # Pure sum of line totals after line discounts, before the sale-level discount.
    subtotal = models.DecimalField(max_digits=14, decimal_places=2, default=ZERO)
    line_discount_amount = models.DecimalField(max_digits=14, decimal_places=2, default=ZERO)
    sale_discount_type = models.CharField(
        max_length=10,
        choices=DiscountType.choices,
        default=DiscountType.NONE,
    )
    sale_discount_value = models.DecimalField(max_digits=14, decimal_places=2, default=ZERO)
    sale_discount_amount = models.DecimalField(max_digits=14, decimal_places=2, default=ZERO)
    total_amount = models.DecimalField(max_digits=14, decimal_places=2, default=ZERO)
    paid_amount = models.DecimalField(max_digits=14, decimal_places=2, default=ZERO)
    refunded_amount = models.DecimalField(max_digits=14, decimal_places=2, default=ZERO)

    note = models.TextField(blank=True, default="")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="sales",
    )

    class Meta:
        db_table = "sales"
        ordering = ("-created_at", "-id")
        verbose_name = "Sotuv"
        verbose_name_plural = "Sotuvlar"
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=["shop", "operation_id"],
                name="uq_sales_shop_operation",
            ),
            models.UniqueConstraint(
                fields=["shop", "number"],
                name="uq_sales_shop_number",
            ),
            models.CheckConstraint(
                condition=Q(sale_type__in=["retail", "wholesale", "mixed"]),
                name="ck_sales_type",
            ),
            models.CheckConstraint(
                condition=Q(status__in=["completed", "returned_partially", "returned"]),
                name="ck_sales_status",
            ),
            models.CheckConstraint(
                condition=Q(sale_discount_type__in=["none", "amount", "percent"]),
                name="ck_sales_discount_type",
            ),
            models.CheckConstraint(
                condition=Q(subtotal__gte=0),
                name="ck_sales_subtotal_non_negative",
            ),
            models.CheckConstraint(
                condition=Q(line_discount_amount__gte=0),
                name="ck_sales_line_discount_non_negative",
            ),
            models.CheckConstraint(
                condition=Q(sale_discount_value__gte=0),
                name="ck_sales_discount_value_non_negative",
            ),
            models.CheckConstraint(
                condition=Q(sale_discount_amount__gte=0),
                name="ck_sales_sale_discount_non_negative",
            ),
            models.CheckConstraint(
                condition=Q(total_amount__gte=0),
                name="ck_sales_total_non_negative",
            ),
            models.CheckConstraint(
                condition=Q(paid_amount__gte=0),
                name="ck_sales_paid_non_negative",
            ),
            models.CheckConstraint(
                condition=Q(refunded_amount__gte=0),
                name="ck_sales_refunded_non_negative",
            ),
            models.CheckConstraint(
                condition=Q(
                    total_amount__gte=F("paid_amount") + F("refunded_amount"),
                ),
                name="ck_sales_paid_refunded_lte_total",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=["shop", "-created_at"], name="ix_sales_shop_created"),
            models.Index(
                fields=["shop", "customer", "-created_at"],
                name="ix_sales_shop_customer_created",
            ),
            models.Index(fields=["shop", "status"], name="ix_sales_shop_status"),
        ]

    @property
    def outstanding(self) -> Decimal:
        """BR-PAY-02: total - paid - refunded, never below zero."""
        value = self.total_amount - self.paid_amount - self.refunded_amount
        if value < ZERO:
            value = ZERO
        return value.quantize(MONEY)

    def __str__(self) -> str:
        return self.number


class SaleItem(TimeStampedModel):
    """Immutable snapshot of one sold line (BR-SAL-04, BR-HIS-01)."""

    class PricingMode(models.TextChoices):
        RETAIL = "retail", "Chakana"
        WHOLESALE = "wholesale", "Ulgurji"
        TIER = "tier", "Pog'ona"
        CUSTOM = "custom", "Qo'lda"

    class DiscountType(models.TextChoices):
        NONE = "none", "Yo'q"
        AMOUNT = "amount", "Summa"
        PERCENT = "percent", "Foiz"

    sale = models.ForeignKey(Sale, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey(
        "catalog.Product",
        on_delete=models.PROTECT,
        related_name="sale_items",
    )
    variant = models.ForeignKey(
        "catalog.ProductVariant",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="sale_items",
    )
    pack_template = models.ForeignKey(
        "catalog.PackTemplate",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="sale_items",
    )
    product_name = models.CharField(max_length=200)
    unit_name = models.CharField(max_length=50)
    # Snapshot of how many items were in one pack for historical receipts.
    pack_size = models.PositiveIntegerField(default=1)
    composition_snapshot = models.JSONField(default=list, blank=True)
    quantity = models.DecimalField(max_digits=14, decimal_places=3)
    unit_price = models.DecimalField(max_digits=14, decimal_places=2)
    unit_cost = models.DecimalField(max_digits=14, decimal_places=2)
    pricing_mode = models.CharField(max_length=16, choices=PricingMode.choices)
    gross_amount = models.DecimalField(max_digits=14, decimal_places=2)
    discount_type = models.CharField(
        max_length=10,
        choices=DiscountType.choices,
        default=DiscountType.NONE,
    )
    discount_value = models.DecimalField(max_digits=14, decimal_places=2, default=ZERO)
    discount_amount = models.DecimalField(max_digits=14, decimal_places=2, default=ZERO)
    line_total = models.DecimalField(max_digits=14, decimal_places=2)
    returned_quantity = models.DecimalField(max_digits=14, decimal_places=3, default=ZERO)

    class Meta:
        db_table = "sale_items"
        ordering = ("created_at", "id")
        verbose_name = "Sotuv qatori"
        verbose_name_plural = "Sotuv qatorlari"
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=Q(quantity__gt=0),
                name="ck_sale_items_quantity_positive",
            ),
            models.CheckConstraint(
                condition=Q(pack_size__gte=1),
                name="ck_sale_items_pack_size_gte_1",
            ),
            models.CheckConstraint(
                condition=Q(variant__isnull=True, pack_template__isnull=True)
                | Q(variant__isnull=False, pack_template__isnull=False),
                name="ck_sale_item_variant_template_pair",
            ),
            models.CheckConstraint(
                condition=Q(returned_quantity__gte=0),
                name="ck_sale_items_returned_non_negative",
            ),
            models.CheckConstraint(
                condition=Q(returned_quantity__lte=F("quantity")),
                name="ck_sale_items_returned_lte_quantity",
            ),
            models.CheckConstraint(
                condition=Q(unit_price__gte=0),
                name="ck_sale_items_unit_price_non_negative",
            ),
            models.CheckConstraint(
                condition=Q(unit_cost__gte=0),
                name="ck_sale_items_unit_cost_non_negative",
            ),
            models.CheckConstraint(
                condition=Q(pricing_mode__in=["retail", "wholesale", "tier", "custom"]),
                name="ck_sale_items_pricing_mode",
            ),
            models.CheckConstraint(
                condition=Q(discount_type__in=["none", "amount", "percent"]),
                name="ck_sale_items_discount_type",
            ),
            models.CheckConstraint(
                condition=Q(discount_value__gte=0),
                name="ck_sale_items_discount_value_non_negative",
            ),
            models.CheckConstraint(
                condition=Q(discount_amount__gte=0),
                name="ck_sale_items_discount_amount_non_negative",
            ),
            models.CheckConstraint(
                condition=Q(line_total__gte=0),
                name="ck_sale_items_line_total_non_negative",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=["product", "created_at"], name="ix_sale_items_product_created"),
        ]

    def save(self, *args: Any, **kwargs: Any) -> None:
        if not self._state.adding:
            # Only the return accumulator may change after insert (M5); snapshots never do.
            update_fields = kwargs.get("update_fields")
            if update_fields is None or set(update_fields) - {"returned_quantity", "updated_at"}:
                raise AppendOnlyError("sale_items snapshots are immutable (BR-SAL-04)")
        super().save(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> tuple[int, dict[str, int]]:
        raise AppendOnlyError("sale_items cannot be deleted (BR-SAL-01)")

    def __str__(self) -> str:
        return f"{self.product_name} x {self.quantity}"


class Payment(TimeStampedModel):
    """Append-only money-in record. A reversal is a new row with ``reversal_of``."""

    class Method(models.TextChoices):
        CASH = "cash", "Naqd"
        CARD = "card", "Karta"

    shop = models.ForeignKey("shops.Shop", on_delete=models.CASCADE, related_name="payments")
    sale = models.ForeignKey(Sale, on_delete=models.PROTECT, related_name="payments")
    operation_id = models.UUIDField()
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    method = models.CharField(max_length=10, choices=Method.choices)
    paid_at = models.DateTimeField(default=timezone.now)
    reversal_of = models.OneToOneField(
        "self",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="reversal",
    )
    reason = models.CharField(max_length=300, blank=True, default="")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="payments",
    )

    class Meta:
        db_table = "payments"
        ordering = ("created_at", "id")
        verbose_name = "To'lov"
        verbose_name_plural = "To'lovlar"
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=["shop", "operation_id"],
                name="uq_payments_shop_operation",
            ),
            models.CheckConstraint(
                condition=Q(amount__gt=0),
                name="ck_payments_amount_positive",
            ),
            models.CheckConstraint(
                condition=Q(method__in=["cash", "card"]),
                name="ck_payments_method",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=["shop", "sale"], name="ix_payments_shop_sale"),
            models.Index(fields=["shop", "created_at"], name="ix_payments_shop_created"),
        ]

    @property
    def is_reversal(self) -> bool:
        return self.reversal_of_id is not None

    def save(self, *args: Any, **kwargs: Any) -> None:
        if not self._state.adding:
            raise AppendOnlyError("payments are append-only (BR-PAY-01)")
        super().save(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> tuple[int, dict[str, int]]:
        raise AppendOnlyError("payments are append-only (BR-PAY-01)")

    def __str__(self) -> str:
        prefix = "reversal " if self.is_reversal else ""
        return f"{prefix}{self.method} {self.amount}"
