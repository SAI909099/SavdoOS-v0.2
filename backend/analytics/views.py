import json
from collections.abc import Mapping
from typing import Any, cast

from django.http import HttpResponse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework.renderers import BaseRenderer, JSONRenderer
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.utils.encoders import JSONEncoder
from rest_framework.views import APIView

from accounts.models import User
from accounts.services import require_shop
from analytics import services
from analytics.serializers import AnalyticsSaleSerializer
from core.errors import ValidationError
from core.pagination import paginate

XLSX_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


class XLSXRenderer(BaseRenderer):
    """Allow authenticated file clients to request the export with its own media type.

    The export view returns an ``HttpResponse`` directly; this renderer only makes
    DRF's content negotiation accept the XLSX ``Accept`` header instead of answering
    with ``406 Not Acceptable``.
    """

    media_type = XLSX_CONTENT_TYPE
    format = "xlsx"
    charset = None

    def render(
        self,
        data: Any,
        accepted_media_type: str | None = None,
        renderer_context: Mapping[str, Any] | None = None,
    ) -> bytes:
        if isinstance(data, bytes):
            return data
        # Keep DRF error envelopes (for example an expired token or a bad filter)
        # renderable with an XLSX Accept header instead of masking them as a 500.
        return json.dumps(data, cls=JSONEncoder, ensure_ascii=False).encode("utf-8")


def _range_params(request: Request) -> tuple[str | None, str | None]:
    params = request.query_params
    return params.get("from"), params.get("to")


class AnalyticsSummaryView(APIView):
    @extend_schema(responses=OpenApiTypes.OBJECT)
    def get(self, request: Request) -> Response:
        shop = require_shop(cast(User, request.user))
        date_from, date_to = _range_params(request)
        return Response({"data": services.summary(shop, date_from=date_from, date_to=date_to)})


class AnalyticsDebtsView(APIView):
    @extend_schema(responses=OpenApiTypes.OBJECT)
    def get(self, request: Request) -> Response:
        shop = require_shop(cast(User, request.user))
        return Response({"data": services.debt_overview(shop)})


class TopProductsView(APIView):
    @extend_schema(responses=OpenApiTypes.OBJECT)
    def get(self, request: Request) -> Response:
        shop = require_shop(cast(User, request.user))
        date_from, date_to = _range_params(request)
        params = request.query_params
        raw_limit = params.get("limit")
        try:
            limit = int(raw_limit) if raw_limit is not None else 10
        except ValueError:
            raise ValidationError("limit noto'g'ri") from None
        rows = services.top_products(
            shop,
            date_from=date_from,
            date_to=date_to,
            sort=params.get("sort") or "quantity",
            limit=limit,
        )
        return Response({"data": rows})


class AnalyticsSalesView(APIView):
    @extend_schema(responses=AnalyticsSaleSerializer(many=True))
    def get(self, request: Request) -> Response:
        shop = require_shop(cast(User, request.user))
        date_from, date_to = _range_params(request)
        params = request.query_params
        queryset = services.report_sales(
            shop,
            date_from=date_from,
            date_to=date_to,
            q=params.get("q"),
            status=params.get("status"),
        )
        items, page = paginate(request, queryset)
        return Response(
            {
                "data": AnalyticsSaleSerializer(items, many=True).data,
                "page": page,
            }
        )


class StockValueView(APIView):
    @extend_schema(responses=OpenApiTypes.OBJECT)
    def get(self, request: Request) -> Response:
        shop = require_shop(cast(User, request.user))
        return Response({"data": services.stock_value(shop)})


class AnalyticsExportView(APIView):
    renderer_classes = [JSONRenderer, XLSXRenderer]  # noqa: RUF012

    @extend_schema(responses={(200, XLSX_CONTENT_TYPE): OpenApiTypes.BINARY})
    def get(self, request: Request) -> HttpResponse:
        shop = require_shop(cast(User, request.user))
        date_from, date_to = _range_params(request)
        content, filename = services.export_workbook(
            shop,
            date_from=date_from,
            date_to=date_to,
        )
        response = HttpResponse(content, content_type=XLSX_CONTENT_TYPE)
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        return response
