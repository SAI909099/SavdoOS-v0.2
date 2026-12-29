"""Cursor pagination for list endpoints (docs/API.md §1).

The cursor is an opaque, URL-safe base64 encoding of the next row offset. It is
deliberately simple for v0.1; callers always pass a deterministically ordered queryset.
"""

import base64
import binascii
from typing import Any, TypeVar

from django.db.models import QuerySet
from rest_framework.request import Request

from core.errors import ValidationError

T = TypeVar("T")

DEFAULT_LIMIT = 20
MAX_LIMIT = 100


def _encode(offset: int) -> str:
    return base64.urlsafe_b64encode(str(offset).encode()).decode().rstrip("=")


def _decode(cursor: str) -> int:
    padding = "=" * (-len(cursor) % 4)
    try:
        raw = base64.urlsafe_b64decode(cursor + padding).decode()
        offset = int(raw)
    except (ValueError, binascii.Error, UnicodeDecodeError):
        raise ValidationError("cursor noto'g'ri") from None
    if offset < 0:
        raise ValidationError("cursor noto'g'ri")
    return offset


def paginate(request: Request, queryset: QuerySet[Any]) -> tuple[list[Any], dict[str, Any]]:
    raw_limit = request.query_params.get("limit")
    try:
        limit = int(raw_limit) if raw_limit is not None else DEFAULT_LIMIT
    except ValueError:
        raise ValidationError("limit noto'g'ri") from None
    limit = max(1, min(limit, MAX_LIMIT))

    raw_cursor = request.query_params.get("cursor")
    offset = _decode(raw_cursor) if raw_cursor else 0

    rows = list(queryset[offset : offset + limit + 1])
    has_more = len(rows) > limit
    items = rows[:limit]
    page = {
        "next_cursor": _encode(offset + limit) if has_more else None,
        "has_more": has_more,
    }
    return items, page
