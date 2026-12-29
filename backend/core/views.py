from django.http import HttpRequest, JsonResponse
from drf_spectacular.utils import extend_schema
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from core import health
from core.errors import error_response


class HealthView(APIView):
    """Public liveness probe. 200 when everything is healthy, 503 when degraded."""

    # A probe must not fail because of a malformed Authorization header.
    authentication_classes = []  # noqa: RUF012
    permission_classes = [AllowAny]  # noqa: RUF012
    throttle_classes = []  # noqa: RUF012

    @extend_schema(
        responses={200: dict, 503: dict},
        description="Reports database and cache reachability. Never raises.",
        auth=[],
    )
    def get(self, request: Request) -> Response:
        body, ok = health.payload()
        return Response({"data": body}, status=200 if ok else 503)


def api_not_found(request: HttpRequest, rest: str = "") -> JsonResponse:
    """Every unmatched /api/v1/* path answers with the JSON envelope, never HTML."""
    return error_response(
        "not_found",
        "Topilmadi",
        {"path": request.path},
        http_status=404,
    )
