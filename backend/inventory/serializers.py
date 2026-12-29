"""DRF serializers for inventory: stock balances, movements, purchases and adjustments."""

from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from rest_framework import serializers

from catalog.models import Product
from catalog.serializers import PackTemplateSerializer, ProductVariantSerializer
from core.fields import PackQuantityField
from inventory.models import (
    ADJUSTMENT_REASON_CODES,
    Purchase,
    PurchaseItem,
    PurchasePayment,
    StockBalance,
    StockMovement,
)


class StockProductSerializer(serializers.ModelSerializer[Product]):
    class Meta:
        model = Product
        fields = ("id", "name", "pack_size")


class StockBalanceSerializer(serializers.ModelSerializer[StockBalance]):
    product = StockProductSerializer(read_only=True)
    variant = ProductVariantSerializer(read_only=True)
    pack_template = PackTemplateSerializer(read_only=True)
    location_name = serializers.CharField(source="location.name", read_only=True)

    class Meta:
        model = StockBalance
        fields = ("id", "product", "variant", "pack_template", "location_name", "quantity")


class StockMovementSerializer(serializers.ModelSerializer[StockMovement]):
    product = StockProductSerializer(read_only=True)
    variant = ProductVariantSerializer(read_only=True)
    pack_template = PackTemplateSerializer(read_only=True)
    location_name = serializers.CharField(source="location.name", read_only=True)

    class Meta:
        model = StockMovement
        fields = (
            "id",
            "product",
            "variant",
            "pack_template",
            "composition_snapshot",
            "location_name",
            "quantity_delta",
            "movement_type",
            "reason_code",
            "reference_type",
            "reference_id",
            "unit_cost",
            "note",
            "created_at",
        )


class LowStockSerializer(serializers.ModelSerializer[Product]):
    stock_quantity = serializers.DecimalField(max_digits=14, decimal_places=3, read_only=True)

    class Meta:
        model = Product
        fields = ("id", "name", "pack_size", "min_stock", "stock_quantity")


class PurchaseItemSerializer(serializers.ModelSerializer[PurchaseItem]):
    product = StockProductSerializer(read_only=True)
    variant = ProductVariantSerializer(read_only=True)
    pack_template = PackTemplateSerializer(read_only=True)
    line_total = serializers.SerializerMethodField()

    class Meta:
        model = PurchaseItem
        fields = (
            "id",
            "product",
            "variant",
            "pack_template",
            "product_name",
            "pack_size",
            "composition_snapshot",
            "quantity",
            "unit_cost",
            "line_total",
        )

    def get_line_total(self, obj: PurchaseItem) -> str:
        total = (obj.quantity * obj.unit_cost).quantize(
            Decimal("0.01"),
            rounding=ROUND_HALF_UP,
        )
        return str(total)


class PurchasePaymentSerializer(serializers.ModelSerializer[PurchasePayment]):
    class Meta:
        model = PurchasePayment
        fields = ("id", "amount", "method", "paid_at", "created_at")


class PurchaseSerializer(serializers.ModelSerializer[Purchase]):
    supplier_name = serializers.SerializerMethodField()
    items = PurchaseItemSerializer(many=True, read_only=True)
    payments = PurchasePaymentSerializer(many=True, read_only=True)
    outstanding = serializers.SerializerMethodField()

    class Meta:
        model = Purchase
        fields = (
            "id",
            "number",
            "supplier",
            "supplier_name",
            "total_amount",
            "paid_amount",
            "outstanding",
            "note",
            "cost_updated",
            "items",
            "payments",
            "created_at",
        )

    def get_supplier_name(self, obj: Purchase) -> str | None:
        return obj.supplier.name if obj.supplier else None

    def get_outstanding(self, obj: Purchase) -> str:
        return str(obj.outstanding)


class PurchaseItemInputSerializer(serializers.Serializer[Any]):
    product_id = serializers.UUIDField()
    variant_id = serializers.UUIDField(required=False, allow_null=True, default=None)
    pack_template_id = serializers.UUIDField(required=False, allow_null=True, default=None)
    quantity = PackQuantityField()
    unit_cost = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=0)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if (attrs.get("variant_id") is None) != (attrs.get("pack_template_id") is None):
            raise serializers.ValidationError("Variant va pachka tarkibi birga kiritilishi kerak")
        return attrs


class PurchaseCreateSerializer(serializers.Serializer[Any]):
    supplier_id = serializers.UUIDField(required=False, allow_null=True, default=None)
    update_cost = serializers.BooleanField(required=False, default=False)
    note = serializers.CharField(required=False, allow_blank=True, default="")
    paid_amount = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
        min_value=0,
        required=False,
        allow_null=True,
        default=None,
    )
    payment_method = serializers.ChoiceField(
        choices=PurchasePayment.Method.choices,
        required=False,
        default=PurchasePayment.Method.CASH,
    )
    items = PurchaseItemInputSerializer(many=True, allow_empty=False)


class PurchasePaymentCreateSerializer(serializers.Serializer[Any]):
    operation_id = serializers.UUIDField()
    method = serializers.ChoiceField(choices=PurchasePayment.Method.choices)
    amount = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
        min_value=Decimal("0.01"),
    )


class AdjustmentCreateSerializer(serializers.Serializer[Any]):
    product_id = serializers.UUIDField()
    variant_id = serializers.UUIDField(required=False, allow_null=True, default=None)
    pack_template_id = serializers.UUIDField(required=False, allow_null=True, default=None)
    quantity_delta = PackQuantityField(allow_negative=True)
    reason_code = serializers.ChoiceField(choices=ADJUSTMENT_REASON_CODES)
    note = serializers.CharField(required=False, allow_blank=True, default="")

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if (attrs.get("variant_id") is None) != (attrs.get("pack_template_id") is None):
            raise serializers.ValidationError("Variant va pachka tarkibi birga kiritilishi kerak")
        return attrs
