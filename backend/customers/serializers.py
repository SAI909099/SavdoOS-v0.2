"""DRF serializers for customers (shape validation only; rules live in services)."""

from typing import Any

from rest_framework import serializers

from customers.models import Customer


class CustomerSerializer(serializers.ModelSerializer[Customer]):
    class Meta:
        model = Customer
        fields = (
            "id",
            "name",
            "phone",
            "note",
            "is_archived",
            "telegram_id",
            "telegram_username",
            "telegram_linked_at",
            "created_at",
            "updated_at",
        )


class CustomerCreateSerializer(serializers.Serializer[Any]):
    name = serializers.CharField(max_length=150)
    phone = serializers.CharField(max_length=30)
    note = serializers.CharField(required=False, allow_blank=True, default="")


class CustomerUpdateSerializer(serializers.Serializer[Any]):
    name = serializers.CharField(max_length=150, required=False)
    phone = serializers.CharField(max_length=30, required=False)
    note = serializers.CharField(required=False, allow_blank=True)
    is_archived = serializers.BooleanField(required=False)


class CustomerBalanceSerializer(serializers.Serializer[Any]):
    customer_id = serializers.UUIDField()
    sales_count = serializers.IntegerField()
    total_sales = serializers.DecimalField(max_digits=14, decimal_places=2)
    paid_amount = serializers.DecimalField(max_digits=14, decimal_places=2)
    refunded_amount = serializers.DecimalField(max_digits=14, decimal_places=2)
    outstanding = serializers.DecimalField(max_digits=14, decimal_places=2)


class DebtorSerializer(serializers.Serializer[Any]):
    customer_id = serializers.UUIDField()
    name = serializers.CharField()
    phone = serializers.CharField()
    sales_count = serializers.IntegerField()
    outstanding = serializers.DecimalField(max_digits=14, decimal_places=2)
    is_archived = serializers.BooleanField()
