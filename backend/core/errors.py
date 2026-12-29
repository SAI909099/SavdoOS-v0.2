"""Domain errors and the single API error envelope.

Contract: docs/API.md §2–§3. Codes are stable; messages are human-facing.
Views and serializers never build error responses themselves — they raise.
"""

from typing import Any

from django.http import Http404, JsonResponse
from rest_framework import status
from rest_framework.exceptions import APIException
from rest_framework.exceptions import ValidationError as DRFValidationError
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

from core.context import get_request_id


class DomainError(Exception):
    """Base class for business-rule violations."""

    code = "domain_error"
    http_status: int = status.HTTP_400_BAD_REQUEST
    default_message = "So'rov bajarilmadi"

    def __init__(
        self,
        message: str | None = None,
        details: dict[str, Any] | None = None,
        code: str | None = None,
        http_status: int | None = None,
    ) -> None:
        self.message = message or self.default_message
        self.details = details or {}
        if code is not None:
            self.code = code
        if http_status is not None:
            self.http_status = http_status
        super().__init__(self.message)


class NotFound(DomainError):
    code = "not_found"
    http_status = status.HTTP_404_NOT_FOUND
    default_message = "Topilmadi"


class ValidationError(DomainError):
    code = "validation_error"
    http_status = status.HTTP_422_UNPROCESSABLE_ENTITY
    default_message = "Ma'lumotlar noto'g'ri"


class InvalidQuantity(ValidationError):
    """BR-MON-05 / BR-SAL-09: quantities are positive whole packs."""

    code = "invalid_quantity"
    default_message = "Miqdor musbat butun pachka bo'lishi kerak"


class AuthExpired(DomainError):
    code = "auth_expired"
    http_status = status.HTTP_401_UNAUTHORIZED
    default_message = "Sessiya tugagan, ilovani qayta oching"


class PermissionDenied(DomainError):
    code = "permission_denied"
    http_status = status.HTTP_403_FORBIDDEN
    default_message = "Ruxsat yo'q"


class Conflict(DomainError):
    code = "conflict"
    http_status = status.HTTP_409_CONFLICT
    default_message = "Amalni bajarib bo'lmadi"


class InsufficientStock(Conflict):
    code = "insufficient_stock"
    default_message = "Omborda yetarli mahsulot yo'q"


class CustomerRequired(DomainError):
    code = "customer_required"
    http_status = status.HTTP_422_UNPROCESSABLE_ENTITY
    default_message = "Qarzga sotish uchun mijoz tanlanishi kerak"


class OverpaymentRejected(Conflict):
    code = "overpayment_rejected"
    default_message = "To'lov qoldiqdan katta"


class PriceMissing(DomainError):
    code = "price_missing"
    http_status = status.HTTP_422_UNPROCESSABLE_ENTITY
    default_message = "Bu mahsulot uchun narx belgilanmagan"


class RefundExceedsPaid(Conflict):
    code = "refund_exceeds_paid"
    default_message = "Qaytarish mumkin bo'lgan summadan oshib ketdi"


class ReturnExceedsSold(Conflict):
    code = "return_exceeds_sold"
    default_message = "Qaytarilgan miqdor sotilganidan katta"


_STATUS_TO_CODE = {
    400: "validation_error",
    401: "auth_required",
    403: "permission_denied",
    404: "not_found",
    405: "method_not_allowed",
    409: "conflict",
    429: "rate_limited",
    500: "internal_error",
}


def error_payload(code: str, message: str, details: Any | None = None) -> dict[str, Any]:
    return {
        "error": {
            "code": code,
            "message": message,
            "details": details or {},
            "request_id": get_request_id(),
        }
    }


def error_response(
    code: str,
    message: str,
    details: Any | None = None,
    http_status: int = status.HTTP_400_BAD_REQUEST,
) -> JsonResponse:
    """JSON envelope for non-DRF paths (404 catch-all, middleware failures)."""
    return JsonResponse(error_payload(code, message, details), status=http_status)


def api_exception_handler(exc: Exception, context: dict[str, Any]) -> Response:
    """Map domain and DRF exceptions onto the documented envelope."""
    if isinstance(exc, DomainError):
        return Response(
            error_payload(exc.code, exc.message, exc.details),
            status=exc.http_status,
        )

    if isinstance(exc, DRFValidationError):
        return Response(
            error_payload("validation_error", "Ma'lumotlar noto'g'ri", exc.detail),
            status=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )

    if isinstance(exc, Http404):
        return Response(error_payload("not_found", "Topilmadi"), status=404)

    response = drf_exception_handler(exc, context)
    if response is None:
        return Response(
            error_payload("internal_error", "Kutilmagan xatolik"),
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    code = _STATUS_TO_CODE.get(response.status_code, "error")
    if response.status_code == 401:
        # Missing/expired access tokens are auth_required; domain errors such as
        # auth_expired and initdata_invalid were handled above.
        code = "auth_required"
    elif response.status_code == 429:
        code = "rate_limited"
    elif isinstance(exc, APIException) and getattr(exc, "default_code", None):
        code = str(exc.default_code)

    detail = response.data
    if isinstance(detail, dict) and "detail" in detail and len(detail) == 1:
        detail = None

    response.data = error_payload(code, "So'rov bajarilmadi", detail)
    return response
