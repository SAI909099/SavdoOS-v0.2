"""The error envelope is a public contract (docs/API.md §2–§3)."""

import pytest
from django.http import Http404
from rest_framework.exceptions import ValidationError as DRFValidationError
from rest_framework.test import APIRequestFactory

from core.context import set_request_id
from core.errors import (
    DomainError,
    InsufficientStock,
    OverpaymentRejected,
    api_exception_handler,
)


@pytest.fixture(autouse=True)
def _request_id() -> None:
    set_request_id("req_test")


def _handle(exc: Exception) -> tuple[int, dict]:
    request = APIRequestFactory().get("/api/v1/anything")
    response = api_exception_handler(exc, {"request": request})
    return response.status_code, response.data


def test_domain_error_uses_its_own_code() -> None:
    status_code, body = _handle(InsufficientStock(details={"available": "0"}))

    assert status_code == 409
    assert body["error"]["code"] == "insufficient_stock"
    assert body["error"]["details"] == {"available": "0"}
    assert body["error"]["request_id"] == "req_test"
    assert body["error"]["message"]  # user-facing Uzbek text present


def test_overpayment_is_409() -> None:
    status_code, body = _handle(OverpaymentRejected())

    assert status_code == 409
    assert body["error"]["code"] == "overpayment_rejected"


def test_generic_domain_error_defaults_to_400() -> None:
    status_code, body = _handle(DomainError("some rule failed"))

    assert status_code == 400
    assert body["error"]["code"] == "domain_error"
    assert body["error"]["message"] == "some rule failed"


def test_drf_validation_error_maps_to_422() -> None:
    status_code, body = _handle(DRFValidationError({"quantity": ["must be > 0"]}))

    assert status_code == 422
    assert body["error"]["code"] == "validation_error"
    assert "quantity" in body["error"]["details"]


def test_http404_maps_to_not_found() -> None:
    status_code, body = _handle(Http404())

    assert status_code == 404
    assert body["error"]["code"] == "not_found"


def test_unexpected_exception_does_not_leak_internals() -> None:
    status_code, body = _handle(RuntimeError("secret internal detail"))

    assert status_code == 500
    assert body["error"]["code"] == "internal_error"
    assert "secret" not in body["error"]["message"]
    assert "secret" not in str(body["error"]["details"])
