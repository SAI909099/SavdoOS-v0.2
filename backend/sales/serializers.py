"""DRF serializers for sales and payments (shape validation only)."""

from decimal import Decimal
from typing import Any

from rest_framework import serializers

from catalog.serializers import PackTemplateSerializer, ProductVariantSerializer
from core.fields import PackQuantityField
from sales.models import Payment, Sale, SaleItem


class DiscountInputSerializer(serializers.Serializer[Any]):
    type = serializers.ChoiceField(choices=("none", "amount", "percent"), default="none")
    value = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
        min_value=Decimal("0"),
        required=False,
        default=Decimal("0"),
    )


class SaleItemInputSerializer(serializers.Serializer[Any]):
    product_id = serializers.UUIDField()
    variant_id = serializers.UUIDField(required=False, allow_null=True, default=None)
    pack_template_id = serializers.UUIDField(required=False, allow_null=True, default=None)
    quantity = PackQuantityField()
    pricing_mode = serializers.ChoiceField(
        choices=("retail", "wholesale", "tier", "custom"),
        required=False,
        default="retail",
    )
    custom_price = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
        min_value=Decimal("0"),
        required=False,
        allow_null=True,
        default=None,
    )
    discount = DiscountInputSerializer(required=False, allow_null=True, default=None)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if (attrs.get("variant_id") is None) != (attrs.get("pack_template_id") is None):
            raise serializers.ValidationError("Variant va pachka tarkibi birga kiritilishi kerak")
        return attrs


class SalePaymentInputSerializer(serializers.Serializer[Any]):
    method = serializers.ChoiceField(choices=("cash", "card"))
    amount = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
        min_value=Decimal("0.01"),
    )


class SaleCreateSerializer(serializers.Serializer[Any]):
    operation_id = serializers.UUIDField()
    customer_id = serializers.UUIDField(required=False, allow_null=True, default=None)
    sale_type = serializers.ChoiceField(
        choices=("retail", "wholesale", "mixed"),
        required=False,
        default="retail",
    )
    note = serializers.CharField(
        max_length=1000,
        required=False,
        allow_blank=True,
        allow_null=True,
        default="",
    )
    sale_discount = DiscountInputSerializer(required=False, allow_null=True, default=None)
    items = SaleItemInputSerializer(many=True, allow_empty=False)
    payments = SalePaymentInputSerializer(many=True, required=False, default=list)


class PaymentCreateSerializer(serializers.Serializer[Any]):
    operation_id = serializers.UUIDField()
    method = serializers.ChoiceField(choices=("cash", "card"))
    amount = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
        min_value=Decimal("0.01"),
    )


class PaymentReverseSerializer(serializers.Serializer[Any]):
    reason = serializers.CharField(max_length=300)


class SaleItemSerializer(serializers.ModelSerializer[SaleItem]):
    product_id = serializers.UUIDField(read_only=True)
    variant = ProductVariantSerializer(read_only=True)
    pack_template = PackTemplateSerializer(read_only=True)

    class Meta:
        model = SaleItem
        fields = (
            "id",
            "product_id",
            "variant",
            "pack_template",
            "product_name",
            "unit_name",
            "pack_size",
            "composition_snapshot",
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
        )


class PaymentSerializer(serializers.ModelSerializer[Payment]):
    sale_id = serializers.UUIDField(read_only=True)
    sale_number = serializers.SerializerMethodField()
    customer_name = serializers.SerializerMethodField()
    reversal_of_id = serializers.UUIDField(read_only=True, allow_null=True)
    is_reversal = serializers.BooleanField(read_only=True)
    sale_outstanding = serializers.SerializerMethodField()

    class Meta:
        model = Payment
        fields = (
            "id",
            "sale_id",
            "sale_number",
            "customer_name",
            "operation_id",
            "amount",
            "method",
            "paid_at",
            "reversal_of_id",
            "is_reversal",
            "reason",
            "sale_outstanding",
            "created_at",
        )

    def get_sale_number(self, obj: Payment) -> str:
        return obj.sale.number

    def get_customer_name(self, obj: Payment) -> str | None:
        customer = obj.sale.customer
        return customer.name if customer else None

    def get_sale_outstanding(self, obj: Payment) -> str:
        return str(obj.sale.outstanding)


class SaleListSerializer(serializers.ModelSerializer[Sale]):
    customer_id = serializers.UUIDField(read_only=True, allow_null=True)
    customer_name = serializers.SerializerMethodField()
    outstanding = serializers.SerializerMethodField()

    class Meta:
        model = Sale
        fields = (
            "id",
            "number",
            "customer_id",
            "customer_name",
            "sale_type",
            "status",
            "total_amount",
            "paid_amount",
            "refunded_amount",
            "outstanding",
            "created_at",
        )

    def get_customer_name(self, obj: Sale) -> str | None:
        return obj.customer.name if obj.customer else None

    def get_outstanding(self, obj: Sale) -> str:
        return str(obj.outstanding)


class CustomerSaleSummarySerializer(serializers.Serializer[Any]):
    customer_id = serializers.UUIDField(allow_null=True)
    customer_name = serializers.CharField(allow_null=True)
    customer_phone = serializers.CharField(allow_null=True)
    sales_count = serializers.IntegerField()
    total_amount = serializers.DecimalField(
        source="total_sales",
        max_digits=18,
        decimal_places=2,
    )
    paid_amount = serializers.DecimalField(
        source="paid_sales",
        max_digits=18,
        decimal_places=2,
    )
    refunded_amount = serializers.DecimalField(
        source="refunded_sales",
        max_digits=18,
        decimal_places=2,
    )
    outstanding = serializers.SerializerMethodField()
    last_sale_at = serializers.DateTimeField()
    last_sale_id = serializers.SerializerMethodField()

    def get_outstanding(self, obj: dict[str, Any]) -> str:
        outstanding = obj["total_sales"] - obj["paid_sales"] - obj["refunded_sales"]
        return str(outstanding.quantize(Decimal("0.01")))

    def get_last_sale_id(self, obj: dict[str, Any]) -> str | None:
        sale_ids: list[Any] = obj.get("sale_ids") or []
        return str(sale_ids[0]) if sale_ids else None


class SaleDetailSerializer(serializers.ModelSerializer[Sale]):
    customer_id = serializers.UUIDField(read_only=True, allow_null=True)
    customer_name = serializers.SerializerMethodField()
    customer_phone = serializers.SerializerMethodField()
    created_by_name = serializers.SerializerMethodField()
    outstanding = serializers.SerializerMethodField()
    items = SaleItemSerializer(many=True, read_only=True)
    payments = PaymentSerializer(many=True, read_only=True)
    returns = serializers.SerializerMethodField()

    class Meta:
        model = Sale
        fields = (
            "id",
            "number",
            "customer_id",
            "customer_name",
            "customer_phone",
            "created_by_name",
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
            "outstanding",
            "note",
            "items",
            "payments",
            "returns",
            "created_at",
        )

    def get_customer_name(self, obj: Sale) -> str | None:
        return obj.customer.name if obj.customer else None

    def get_outstanding(self, obj: Sale) -> str:
        return str(obj.outstanding)

    def get_customer_phone(self, obj: Sale) -> str | None:
        return obj.customer.phone if obj.customer else None

    def get_created_by_name(self, obj: Sale) -> str | None:
        if obj.created_by is None:
            return None
        return obj.created_by.get_full_name() or str(
            obj.created_by.telegram_id or obj.created_by.pk
        )

    def get_returns(self, obj: Sale) -> list[Any]:
        # Returns are delivered in M5; the key is part of the contract now.
        return []
