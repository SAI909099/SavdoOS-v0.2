"""Date filters interpreted in the shop timezone (Asia/Tashkent), docs/API.md section 1."""

from datetime import date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from core.errors import ValidationError

TASHKENT = ZoneInfo("Asia/Tashkent")


def _parse_bound(raw: str, field: str) -> tuple[datetime, bool]:
    text = raw.strip()
    try:
        if len(text) == 10:
            parsed_date = date.fromisoformat(text)
            return datetime.combine(parsed_date, time.min, tzinfo=TASHKENT), True
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=TASHKENT)
        return parsed, False
    except ValueError:
        raise ValidationError(f"{field} sanasi noto'g'ri (YYYY-MM-DD)") from None


def apply_date_range(
    queryset: Any,
    field_name: str,
    date_from: str | None,
    date_to: str | None,
) -> Any:
    """Filter ``field_name`` by inclusive Tashkent calendar dates or ISO datetimes."""
    if date_from:
        start, _ = _parse_bound(date_from, "from")
        queryset = queryset.filter(**{f"{field_name}__gte": start})
    if date_to:
        end, date_only = _parse_bound(date_to, "to")
        if date_only:
            queryset = queryset.filter(
                **{f"{field_name}__lt": end + timedelta(days=1)},
            )
        else:
            queryset = queryset.filter(**{f"{field_name}__lte": end})
    return queryset
