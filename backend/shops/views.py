"""``/shop``: read the active shop or finish onboarding by creating it."""

from typing import cast

from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import User
from accounts.serializers import ShopSummarySerializer, shop_summary
from accounts.services import active_membership
from shops.serializers import ShopCreateSerializer
from shops.services.create_shop import create_shop_with_owner


class ShopView(APIView):
    @extend_schema(responses=ShopSummarySerializer(allow_null=True))
    def get(self, request: Request) -> Response:
        membership = active_membership(cast(User, request.user))
        return Response({"data": shop_summary(membership) if membership else None})

    @extend_schema(request=ShopCreateSerializer, responses=ShopSummarySerializer)
    def post(self, request: Request) -> Response:
        user = cast(User, request.user)
        serializer = ShopCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        create_shop_with_owner(owner=user, name=serializer.validated_data["name"])

        membership = active_membership(user)
        if membership is None:  # pragma: no cover - defensive, service just created it
            raise RuntimeError("Membership was not created with the shop")
        return Response({"data": shop_summary(membership)}, status=status.HTTP_201_CREATED)
