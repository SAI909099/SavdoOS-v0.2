"""Customer bot API: shareable deep link and live event feed for the web app."""

from typing import cast

from django.conf import settings
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import User
from accounts.services import require_shop
from customers.models import Customer
from notifications.models import CustomerBotEvent
from notifications.serializers import (
    CustomerBotEventSerializer,
    CustomerBotLinkSerializer,
)


class CustomerBotLinkView(APIView):
    @extend_schema(responses=CustomerBotLinkSerializer)
    def get(self, request: Request) -> Response:
        shop = require_shop(cast(User, request.user))
        username = (settings.CUSTOMER_BOT_USERNAME or "").strip().lstrip("@")
        configured = bool((settings.CUSTOMER_BOT_TOKEN or "").strip())
        url = f"https://t.me/{username}?start={shop.id}" if username else None
        linked = Customer.objects.filter(
            shop=shop,
            telegram_id__isnull=False,
            is_archived=False,
        ).count()
        return Response(
            {
                "data": {
                    "configured": configured,
                    "username": username or None,
                    "url": url,
                    "linked_customers": linked,
                }
            }
        )


class CustomerBotEventsView(APIView):
    @extend_schema(
        parameters=[
            OpenApiParameter(
                name="limit",
                type=int,
                location=OpenApiParameter.QUERY,
                description="Maximum number of events to return (1-50, default 20).",
            )
        ],
        responses=CustomerBotEventSerializer(many=True),
    )
    def get(self, request: Request) -> Response:
        shop = require_shop(cast(User, request.user))
        raw_limit = request.query_params.get("limit", "20")
        try:
            limit = int(raw_limit)
        except (TypeError, ValueError):
            limit = 20
        limit = max(1, min(limit, 50))
        events = list(
            CustomerBotEvent.objects.filter(shop=shop)
            .select_related("customer")
            .order_by("-created_at", "-id")[:limit]
        )
        return Response({"data": CustomerBotEventSerializer(events, many=True).data})
