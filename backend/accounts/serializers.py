"""Serialization of identity and the shop summary every auth response carries."""

from typing import Any

from rest_framework import serializers

from accounts.models import Membership, User


class UserSerializer(serializers.ModelSerializer[User]):
    class Meta:
        model = User
        fields = ("id", "telegram_id", "first_name", "last_name", "phone", "language")


class ShopSummarySerializer(serializers.ModelSerializer[Membership]):
    id = serializers.UUIDField(source="shop_id")
    name = serializers.CharField(source="shop.name")

    class Meta:
        model = Membership
        fields = ("id", "name", "role")


class MeSerializer(serializers.Serializer):
    user = UserSerializer()
    shop = ShopSummarySerializer(allow_null=True)
    onboarding_required = serializers.BooleanField()


def shop_summary(membership: Membership) -> dict[str, Any]:
    return ShopSummarySerializer(membership).data
