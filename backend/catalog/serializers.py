"""DRF serializers for the catalog API. Shape validation only; rules live in services."""

from decimal import Decimal
from typing import Any

from django.db.models import Sum
from rest_framework import serializers

from catalog.models import (
    Category,
    PackCompositionLine,
    PackTemplate,
    Product,
    ProductPriceTier,
    ProductVariant,
    Supplier,
)
from core.fields import PackQuantityField, PackSizeField

STOCK_QUANT = Decimal("0.001")


class CategorySerializer(serializers.ModelSerializer[Category]):
    class Meta:
        model = Category
        fields = ("id", "name")


class CategoryInputSerializer(serializers.Serializer[Any]):
    name = serializers.CharField(max_length=100)


class SupplierSerializer(serializers.ModelSerializer[Supplier]):
    class Meta:
        model = Supplier
        fields = ("id", "name", "phone")


class SupplierCreateSerializer(serializers.Serializer[Any]):
    name = serializers.CharField(max_length=150)
    phone = serializers.CharField(max_length=20, required=False, allow_blank=True, default="")


class SupplierUpdateSerializer(serializers.Serializer[Any]):
    name = serializers.CharField(max_length=150, required=False)
    phone = serializers.CharField(max_length=20, required=False, allow_blank=True)


class PriceTierSerializer(serializers.ModelSerializer[ProductPriceTier]):
    class Meta:
        model = ProductPriceTier
        fields = ("id", "min_quantity", "price")


class PriceTierInputSerializer(serializers.Serializer[Any]):
    min_quantity = serializers.IntegerField(min_value=2)
    price = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=0)


class ProductSerializer(serializers.ModelSerializer[Product]):
    category = CategorySerializer(read_only=True)
    image = serializers.SerializerMethodField()
    price_tiers = PriceTierSerializer(many=True, read_only=True)
    stock_quantity = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = (
            "id",
            "name",
            "sku",
            "barcode",
            "category",
            "cost_price",
            "retail_price",
            "wholesale_price",
            "min_stock",
            "pack_size",
            "stock_quantity",
            "image",
            "is_archived",
            "price_tiers",
            "created_at",
            "updated_at",
        )

    def get_image(self, obj: Product) -> str | None:
        if not obj.image:
            return None
        url = obj.image.url
        request = self.context.get("request")
        if request is not None:
            return str(request.build_absolute_uri(url))
        return url

    def get_stock_quantity(self, obj: Product) -> str:
        value = getattr(obj, "stock_quantity", None)
        if value is None:
            value = obj.balances.aggregate(total=Sum("quantity"))["total"] or Decimal("0")
        return str(value.quantize(STOCK_QUANT))


class ProductCreateSerializer(serializers.Serializer[Any]):
    name = serializers.CharField(max_length=200)
    category_id = serializers.UUIDField(required=False, allow_null=True, default=None)
    sku = serializers.CharField(max_length=100, required=False, allow_null=True, allow_blank=True)
    barcode = serializers.CharField(
        max_length=50, required=False, allow_null=True, allow_blank=True
    )
    cost_price = serializers.DecimalField(
        max_digits=14, decimal_places=2, min_value=0, required=False, default=Decimal("0")
    )
    retail_price = serializers.DecimalField(
        max_digits=14, decimal_places=2, min_value=0, required=False, default=Decimal("0")
    )
    wholesale_price = serializers.DecimalField(
        max_digits=14, decimal_places=2, min_value=0, required=False, default=Decimal("0")
    )
    min_stock = serializers.DecimalField(
        max_digits=14, decimal_places=3, min_value=0, required=False, default=Decimal("0")
    )
    pack_size = PackSizeField(required=False, default=1)
    initial_quantity = PackQuantityField(
        required=False,
        allow_zero=True,
        default=Decimal("0"),
    )


class ProductUpdateSerializer(serializers.Serializer[Any]):
    name = serializers.CharField(max_length=200, required=False)
    category_id = serializers.UUIDField(required=False, allow_null=True)
    sku = serializers.CharField(max_length=100, required=False, allow_null=True, allow_blank=True)
    barcode = serializers.CharField(
        max_length=50, required=False, allow_null=True, allow_blank=True
    )
    cost_price = serializers.DecimalField(
        max_digits=14, decimal_places=2, min_value=0, required=False
    )
    retail_price = serializers.DecimalField(
        max_digits=14, decimal_places=2, min_value=0, required=False
    )
    wholesale_price = serializers.DecimalField(
        max_digits=14, decimal_places=2, min_value=0, required=False
    )
    min_stock = serializers.DecimalField(
        max_digits=14, decimal_places=3, min_value=0, required=False
    )
    pack_size = PackSizeField(required=False)


class ProductImageSerializer(serializers.Serializer[Any]):
    image = serializers.ImageField()


class ProductVariantSerializer(serializers.ModelSerializer[ProductVariant]):
    class Meta:
        model = ProductVariant
        fields = ("id", "product", "color", "sku", "barcode", "is_archived")


class ProductVariantInputSerializer(serializers.Serializer[Any]):
    color = serializers.CharField(max_length=80)
    sku = serializers.CharField(max_length=100, required=False, allow_blank=True, default="")
    barcode = serializers.CharField(max_length=50, required=False, allow_blank=True, default="")


class PackCompositionLineSerializer(serializers.ModelSerializer[PackCompositionLine]):
    class Meta:
        model = PackCompositionLine
        fields = ("size", "pairs")


class PackTemplateSerializer(serializers.ModelSerializer[PackTemplate]):
    composition = PackCompositionLineSerializer(many=True, read_only=True)

    class Meta:
        model = PackTemplate
        fields = ("id", "variant", "name", "composition", "is_locked")


class PackCompositionLineInputSerializer(serializers.Serializer[Any]):
    size = serializers.IntegerField(min_value=1, max_value=100)
    pairs = serializers.IntegerField(min_value=1, max_value=32767)


class PackTemplateInputSerializer(serializers.Serializer[Any]):
    name = serializers.CharField(max_length=100)
    composition = PackCompositionLineInputSerializer(many=True, allow_empty=False)

    def validate_composition(self, value: list[dict[str, int]]) -> list[dict[str, int]]:
        sizes = [line["size"] for line in value]
        if len(sizes) != len(set(sizes)):
            raise serializers.ValidationError("Pachka tarkibida bir o'lcham ikki marta kiritilgan")
        return value
