"""Whole-pack quantity validation shared by catalog, sales, purchases and stock (BR-MON-05).

Quantities are stored as ``NUMERIC(14,3)`` for schema compatibility, but v0.1
sells and tracks products only in whole packs (``pachka``). Services and DRF
fields both call these helpers so fractional/zero/invalid input is rejected
before any database write with ``422 invalid_quantity``.
"""

from decimal import Decimal, InvalidOperation
from typing import Any

from core.errors import InvalidQuantity

ZERO = Decimal("0")
ONE = Decimal("1")


def _as_decimal(value: Any) -> Decimal | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, Decimal):
        parsed = value
    else:
        try:
            parsed = Decimal(str(value).strip())
        except (InvalidOperation, ValueError, AttributeError):
            return None
    return parsed if parsed.is_finite() else None


def validate_whole_quantity(
    value: Any,
    *,
    field: str = "Miqdor",
    error_field: str = "quantity",
    allow_negative: bool = False,
    allow_zero: bool = False,
) -> Decimal:
    """Return a whole Decimal quantity or raise ``InvalidQuantity``.

    Positive quantities are required by default. ``allow_negative=True`` is used
    for signed stock adjustments. ``allow_zero=True`` is used for optional opening
    stock; zero creates no movement and is never stored as a ledger delta.
    """
    details: dict[str, Any] = {"field": error_field}
    parsed = _as_decimal(value)
    if parsed is None:
        raise InvalidQuantity(f"{field} noto'g'ri", details=details)
    if parsed != parsed.to_integral_value():
        raise InvalidQuantity(f"{field} butun pachka bo'lishi kerak", details=details)
    if parsed == ZERO and not allow_zero:
        raise InvalidQuantity(f"{field} nol bo'lishi mumkin emas", details=details)
    if not allow_negative and parsed < ZERO:
        message = (
            f"{field} manfiy bo'lmagan butun pachka bo'lishi kerak"
            if allow_zero
            else f"{field} musbat bo'lishi kerak"
        )
        raise InvalidQuantity(message, details=details)
    if parsed % ONE != ZERO:  # defensive: keeps the whole-pack rule explicit
        raise InvalidQuantity(f"{field} butun pachka bo'lishi kerak", details=details)
    return parsed
