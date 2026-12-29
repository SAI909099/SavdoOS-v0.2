from rest_framework import serializers

from analytics.services import sale_cogs, sale_gross_profit
from sales.models import Sale, SaleItem


class AnalyticsSaleItemSerializer(serializers.ModelSerializer[SaleItem]):
    variant_color = serializers.CharField(
        source="variant.color",
        read_only=True,
        allow_null=True,
    )
    pack_template_name = serializers.CharField(
        source="pack_template.name",
        read_only=True,
        allow_null=True,
    )

    class Meta:
        model = SaleItem
        fields = (
            "product_name",
            "variant_color",
            "pack_template_name",
            "composition_snapshot",
            "quantity",
            "line_total",
        )


class AnalyticsSaleSerializer(serializers.ModelSerializer[Sale]):
    customer_name = serializers.SerializerMethodField()
    outstanding = serializers.SerializerMethodField()
    cogs = serializers.SerializerMethodField()
    gross_profit = serializers.SerializerMethodField()
    items = AnalyticsSaleItemSerializer(many=True, read_only=True)

    class Meta:
        model = Sale
        fields = (
            "id",
            "number",
            "created_at",
            "customer_id",
            "customer_name",
            "status",
            "sale_type",
            "total_amount",
            "paid_amount",
            "refunded_amount",
            "outstanding",
            "cogs",
            "gross_profit",
            "items",
        )

    def get_customer_name(self, obj: Sale) -> str | None:
        return obj.customer.name if obj.customer else None

    def get_outstanding(self, obj: Sale) -> str:
        return str(obj.outstanding)

    def get_cogs(self, obj: Sale) -> str:
        return str(sale_cogs(obj))

    def get_gross_profit(self, obj: Sale) -> str:
        return str(sale_gross_profit(obj))
