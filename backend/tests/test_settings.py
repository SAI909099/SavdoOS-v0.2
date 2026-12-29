"""Settings that encode product decisions (docs/METRICS.md, docs/PRD.md §6)."""

from datetime import timedelta
from typing import Any, cast

from django.conf import settings


def test_timezone_is_tashkent_and_storage_is_utc() -> None:
    assert settings.TIME_ZONE == "Asia/Tashkent"
    assert settings.USE_TZ is True


def test_default_language_is_uzbek() -> None:
    assert settings.LANGUAGE_CODE == "uz"


def test_api_requires_authentication_by_default() -> None:
    rest = cast(dict[str, Any], settings.REST_FRAMEWORK)
    assert rest["DEFAULT_PERMISSION_CLASSES"] == ["rest_framework.permissions.IsAuthenticated"]


def test_jwt_lifetimes_match_security_design() -> None:
    jwt = cast(dict[str, Any], settings.SIMPLE_JWT)
    assert cast(timedelta, jwt["ACCESS_TOKEN_LIFETIME"]).total_seconds() == 15 * 60
    assert cast(timedelta, jwt["REFRESH_TOKEN_LIFETIME"]).days == 14
    assert jwt["AUTH_HEADER_TYPES"] == ("Bearer",)


def test_error_handler_is_installed() -> None:
    rest = cast(dict[str, Any], settings.REST_FRAMEWORK)
    assert rest["EXCEPTION_HANDLER"] == "core.errors.api_exception_handler"


def test_transactions_are_explicit_not_per_request() -> None:
    """Business transactions live in services (docs/ARCHITECTURE.md §3)."""
    databases = cast(dict[str, dict[str, Any]], settings.DATABASES)
    assert databases["default"]["ATOMIC_REQUESTS"] is False
