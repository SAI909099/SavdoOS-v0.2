"""Sales and payments REST endpoints (docs/API.md sections 4 and 5)."""

import logging
from typing import Any, cast
from uuid import UUID

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import User
from accounts.services import require_shop
from core.errors import ValidationError
from core.pagination import paginate
from sales import services
from sales.serializers import (
    CustomerSaleSummarySerializer,
    PaymentCreateSerializer,
    PaymentReverseSerializer,
    PaymentSerializer,
    SaleCreateSerializer,
    SaleDetailSerializer,
    SaleListSerializer,
)

logger = logging.getLogger(__name__)

# BR-MON-06: server recomputes every total; client-supplied money fields are ignored
# and logged as mismatch events (never trusted).
_IGNORED_SALE_KEYS = {
    "total_amount",
    "paid_amount",
    "refunded_amount",
    "outstanding",
    "subtotal",
    "shop_id",
    "number",
    "status",
}
_IGNORED_ITEM_KEYS = {"unit_price", "unit_cost", "total_amount", "line_total", "shop_id"}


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


def _log_ignored_client_fields(data: Any) -> None:
    if not isinstance(data, dict):
        return
    ignored = sorted(key for key in _IGNORED_SALE_KEYS if key in data)
    item_ignored: set[str] = set()
    raw_items = data.get("items")
    if isinstance(raw_items, list):
        for item in raw_items:
            if isinstance(item, dict):
                item_ignored.update(key for key in _IGNORED_ITEM_KEYS if key in item)
    if ignored or item_ignored:
        logger.warning(
            "sale_client_totals_ignored keys=%s item_keys=%s",
            ignored,
            sorted(item_ignored),
        )


class SalesView(APIView):
    @extend_schema(responses=SaleListSerializer(many=True))
    def get(self, request: Request) -> Response:
        shop = require_shop(cast(User, request.user))
        params = request.query_params
        queryset = services.list_sales(
            shop,
            date_from=params.get("from"),
            date_to=params.get("to"),
            customer_id=params.get("customer_id"),
            status=params.get("status"),
            q=params.get("q"),
        )
        items, page = paginate(request, queryset)
        return Response(
            {
                "data": SaleListSerializer(items, many=True).data,
                "page": page,
            }
        )

    @extend_schema(request=SaleCreateSerializer, responses=SaleDetailSerializer)
    def post(self, request: Request) -> Response:
        user = cast(User, request.user)
        shop = require_shop(user)
        key = _require_operation_id(request)
        serializer = SaleCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        if data["operation_id"] != key:
            raise ValidationError(
                "operation_id Idempotency-Key sarlavhasi bilan mos emas",
                details={"field": "operation_id"},
            )
        _log_ignored_client_fields(request.data)
        sale, dedupe = services.create_sale(
            shop,
            user,
            operation_id=key,
            items=list(data["items"]),
            customer_id=data.get("customer_id"),
            sale_type=data.get("sale_type", "retail"),
            note=data.get("note") or "",
            sale_discount=data.get("sale_discount"),
            payments=list(data.get("payments") or []),
        )
        payload = dict(SaleDetailSerializer(sale).data)
        payload["dedupe"] = dedupe
        return Response(
            {"data": payload},
            status=status.HTTP_200_OK if dedupe else status.HTTP_201_CREATED,
        )


class SalesByCustomerView(APIView):
    """One aggregated row per customer, preserving the current filters."""

    @extend_schema(responses=CustomerSaleSummarySerializer(many=True))
    def get(self, request: Request) -> Response:
        shop = require_shop(cast(User, request.user))
        params = request.query_params
        queryset = services.list_sales_by_customer(
            shop,
            date_from=params.get("from"),
            date_to=params.get("to"),
            status=params.get("status"),
            q=params.get("q"),
        )
        items, page = paginate(request, queryset)
        return Response(
            {
                "data": CustomerSaleSummarySerializer(items, many=True).data,
                "page": page,
            }
        )


class SaleDetailView(APIView):
    @extend_schema(responses=SaleDetailSerializer)
    def get(self, request: Request, sale_id: str) -> Response:
        shop = require_shop(cast(User, request.user))
        sale = services.get_sale(shop, sale_id)
        return Response({"data": SaleDetailSerializer(sale).data})


class SalePaymentsView(APIView):
    @extend_schema(request=PaymentCreateSerializer, responses=SaleDetailSerializer)
    def post(self, request: Request, sale_id: str) -> Response:
        user = cast(User, request.user)
        shop = require_shop(user)
        key = _require_operation_id(request)
        serializer = PaymentCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        if data["operation_id"] != key:
            raise ValidationError(
                "operation_id Idempotency-Key sarlavhasi bilan mos emas",
                details={"field": "operation_id"},
            )
        sale, dedupe = services.add_payment(
            shop,
            user,
            sale_id,
            operation_id=key,
            method=data["method"],
            amount=data["amount"],
        )
        payload = dict(SaleDetailSerializer(sale).data)
        payload["dedupe"] = dedupe
        return Response(
            {"data": payload},
            status=status.HTTP_200_OK if dedupe else status.HTTP_201_CREATED,
        )


class SaleReceiptView(APIView):
    @extend_schema(responses=OpenApiTypes.OBJECT)
    def get(self, request: Request, sale_id: str) -> Response:
        shop = require_shop(cast(User, request.user))
        sale = services.get_sale(shop, sale_id)
        return Response({"data": services.build_receipt(shop, sale)})


class PaymentsView(APIView):
    @extend_schema(responses=PaymentSerializer(many=True))
    def get(self, request: Request) -> Response:
        shop = require_shop(cast(User, request.user))
        params = request.query_params
        queryset = services.list_payments(
            shop,
            method=params.get("method"),
            date_from=params.get("from"),
            date_to=params.get("to"),
            sale_id=params.get("sale_id"),
            customer_id=params.get("customer_id"),
        )
        items, page = paginate(request, queryset)
        return Response(
            {
                "data": PaymentSerializer(items, many=True).data,
                "page": page,
            }
        )


class PaymentReverseView(APIView):
    @extend_schema(request=PaymentReverseSerializer, responses=PaymentSerializer)
    def post(self, request: Request, payment_id: str) -> Response:
        user = cast(User, request.user)
        shop = require_shop(user)
        serializer = PaymentReverseSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        payment = services.reverse_payment(
            shop,
            user,
            payment_id,
            reason=serializer.validated_data["reason"],
        )
        return Response(
            {"data": PaymentSerializer(payment).data},
            status=status.HTTP_201_CREATED,
        )
