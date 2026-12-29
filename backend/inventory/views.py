"""Inventory REST endpoints (docs/API.md §4)."""

from typing import cast
from uuid import UUID

from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import User
from accounts.services import require_shop
from core.errors import ValidationError
from core.pagination import paginate
from inventory import services
from inventory.serializers import (
    AdjustmentCreateSerializer,
    LowStockSerializer,
    PurchaseCreateSerializer,
    PurchasePaymentCreateSerializer,
    PurchaseSerializer,
    StockBalanceSerializer,
    StockMovementSerializer,
)


def _require_operation_id(request: Request) -> UUID:
    raw = request.headers.get("Idempotency-Key")
    if not raw or not raw.strip():
        raise ValidationError(
            "Idempotency-Key sarlavhasi kiritilishi kerak",
            details={"header": "Idempotency-Key"},
        )
    try:
        return UUID(raw.strip())
    except ValueError:
        raise ValidationError(
            "Idempotency-Key noto'g'ri",
            details={"header": "Idempotency-Key"},
        ) from None


class StockView(APIView):
    @extend_schema(responses=StockBalanceSerializer(many=True))
    def get(self, request: Request) -> Response:
        shop = require_shop(cast(User, request.user))
        queryset = services.list_stock(shop)
        items, page = paginate(request, queryset)
        data = StockBalanceSerializer(items, many=True).data
        return Response({"data": data, "page": page})


class StockMovementsView(APIView):
    @extend_schema(responses=StockMovementSerializer(many=True))
    def get(self, request: Request) -> Response:
        shop = require_shop(cast(User, request.user))
        params = request.query_params
        queryset = services.list_movements(
            shop,
            product_id=params.get("product_id"),
            movement_type=params.get("type"),
            date_from=params.get("from"),
            date_to=params.get("to"),
        )
        items, page = paginate(request, queryset)
        data = StockMovementSerializer(items, many=True).data
        return Response({"data": data, "page": page})


class LowStockView(APIView):
    @extend_schema(responses=LowStockSerializer(many=True))
    def get(self, request: Request) -> Response:
        shop = require_shop(cast(User, request.user))
        products = services.low_stock(shop)
        return Response({"data": LowStockSerializer(products, many=True).data})


class AdjustmentCreateView(APIView):
    @extend_schema(request=AdjustmentCreateSerializer, responses=StockMovementSerializer)
    def post(self, request: Request) -> Response:
        user = cast(User, request.user)
        shop = require_shop(user)
        serializer = AdjustmentCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        movement = services.create_adjustment(
            shop,
            user,
            product_id=serializer.validated_data["product_id"],
            quantity_delta=serializer.validated_data["quantity_delta"],
            reason_code=serializer.validated_data["reason_code"],
            note=serializer.validated_data.get("note", ""),
            variant_id=serializer.validated_data.get("variant_id"),
            pack_template_id=serializer.validated_data.get("pack_template_id"),
        )
        return Response(
            {"data": StockMovementSerializer(movement).data},
            status=status.HTTP_201_CREATED,
        )


class PurchasesView(APIView):
    @extend_schema(responses=PurchaseSerializer(many=True))
    def get(self, request: Request) -> Response:
        shop = require_shop(cast(User, request.user))
        queryset = services.list_purchases(shop)
        items, page = paginate(request, queryset)
        data = PurchaseSerializer(items, many=True).data
        return Response({"data": data, "page": page})

    @extend_schema(request=PurchaseCreateSerializer, responses=PurchaseSerializer)
    def post(self, request: Request) -> Response:
        user = cast(User, request.user)
        shop = require_shop(user)
        serializer = PurchaseCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        purchase = services.create_purchase(
            shop,
            user,
            items=list(serializer.validated_data["items"]),
            supplier_id=serializer.validated_data.get("supplier_id"),
            update_cost=serializer.validated_data.get("update_cost", False),
            note=serializer.validated_data.get("note", ""),
            paid_amount=serializer.validated_data.get("paid_amount"),
            payment_method=serializer.validated_data.get(
                "payment_method",
                "cash",
            ),
        )
        purchase = services.get_purchase(shop, purchase.id)
        return Response(
            {"data": PurchaseSerializer(purchase).data},
            status=status.HTTP_201_CREATED,
        )


class PurchasePaymentsView(APIView):
    @extend_schema(request=PurchasePaymentCreateSerializer, responses=PurchaseSerializer)
    def post(self, request: Request, purchase_id: str) -> Response:
        user = cast(User, request.user)
        shop = require_shop(user)
        key = _require_operation_id(request)
        serializer = PurchasePaymentCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        if data["operation_id"] != key:
            raise ValidationError(
                "operation_id Idempotency-Key sarlavhasi bilan mos emas",
                details={"field": "operation_id"},
            )
        purchase, dedupe = services.record_purchase_payment(
            shop,
            user,
            purchase_id,
            operation_id=key,
            method=data["method"],
            amount=data["amount"],
        )
        payload = dict(PurchaseSerializer(purchase).data)
        payload["dedupe"] = dedupe
        return Response(
            {"data": payload},
            status=status.HTTP_200_OK if dedupe else status.HTTP_201_CREATED,
        )


class PurchaseDetailView(APIView):
    @extend_schema(responses=PurchaseSerializer)
    def get(self, request: Request, purchase_id: str) -> Response:
        shop = require_shop(cast(User, request.user))
        purchase = services.get_purchase(shop, purchase_id)
        return Response({"data": PurchaseSerializer(purchase).data})
