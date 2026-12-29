"""Customer REST endpoints (docs/API.md section 4)."""

from typing import cast

from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import User
from accounts.services import require_shop
from core.pagination import paginate
from customers import services
from customers.serializers import (
    CustomerBalanceSerializer,
    CustomerCreateSerializer,
    CustomerSerializer,
    CustomerUpdateSerializer,
    DebtorSerializer,
)


def _truthy(value: str | None) -> bool:
    return (value or "").lower() in {"1", "true", "yes"}


class CustomersView(APIView):
    @extend_schema(responses=CustomerSerializer(many=True))
    def get(self, request: Request) -> Response:
        shop = require_shop(cast(User, request.user))
        params = request.query_params
        queryset = services.list_customers(
            shop,
            q=params.get("q"),
            include_archived=_truthy(params.get("include_archived")),
        )
        items, page = paginate(request, queryset)
        return Response(
            {
                "data": CustomerSerializer(items, many=True).data,
                "page": page,
            }
        )

    @extend_schema(request=CustomerCreateSerializer, responses=CustomerSerializer)
    def post(self, request: Request) -> Response:
        user = cast(User, request.user)
        shop = require_shop(user)
        serializer = CustomerCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        customer = services.create_customer(
            shop,
            user,
            name=serializer.validated_data["name"],
            phone=serializer.validated_data["phone"],
            note=serializer.validated_data.get("note", ""),
        )
        return Response(
            {"data": CustomerSerializer(customer).data},
            status=status.HTTP_201_CREATED,
        )


class CustomerDetailView(APIView):
    @extend_schema(responses=CustomerSerializer)
    def get(self, request: Request, customer_id: str) -> Response:
        shop = require_shop(cast(User, request.user))
        customer = services.get_customer(shop, customer_id)
        return Response({"data": CustomerSerializer(customer).data})

    @extend_schema(request=CustomerUpdateSerializer, responses=CustomerSerializer)
    def patch(self, request: Request, customer_id: str) -> Response:
        user = cast(User, request.user)
        shop = require_shop(user)
        serializer = CustomerUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        customer = services.update_customer(
            shop,
            user,
            customer_id,
            data=dict(serializer.validated_data),
        )
        return Response({"data": CustomerSerializer(customer).data})


class DebtorsView(APIView):
    @extend_schema(responses=DebtorSerializer(many=True))
    def get(self, request: Request) -> Response:
        shop = require_shop(cast(User, request.user))
        debtors = services.list_debtors(shop)
        return Response({"data": DebtorSerializer(debtors, many=True).data})


class CustomerBalanceView(APIView):
    @extend_schema(responses=CustomerBalanceSerializer)
    def get(self, request: Request, customer_id: str) -> Response:
        shop = require_shop(cast(User, request.user))
        balance = services.customer_balance(shop, customer_id)
        return Response({"data": CustomerBalanceSerializer(balance).data})


class CustomerSalesView(APIView):
    @extend_schema(responses=None)
    def get(self, request: Request, customer_id: str) -> Response:
        from sales.serializers import SaleListSerializer
        from sales.services import list_sales

        shop = require_shop(cast(User, request.user))
        customer = services.get_customer(shop, customer_id)
        queryset = list_sales(shop, customer_id=customer.id)
        items, page = paginate(request, queryset)
        return Response(
            {
                "data": SaleListSerializer(items, many=True).data,
                "page": page,
            }
        )


class CustomerPaymentsView(APIView):
    @extend_schema(responses=None)
    def get(self, request: Request, customer_id: str) -> Response:
        from sales.serializers import PaymentSerializer
        from sales.services import list_payments

        shop = require_shop(cast(User, request.user))
        customer = services.get_customer(shop, customer_id)
        queryset = list_payments(shop, customer_id=customer.id)
        items, page = paginate(request, queryset)
        return Response(
            {
                "data": PaymentSerializer(items, many=True).data,
                "page": page,
            }
        )
