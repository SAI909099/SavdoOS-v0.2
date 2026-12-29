"""Shared DRF fields that enforce whole-pack quantities (BR-MON-05)."""

from decimal import Decimal, InvalidOperation
from typing import Any

from rest_framework import serializers

from core.errors import InvalidQuantity
from core.quantities import validate_whole_quantity


class PackQuantityField(serializers.DecimalField):
    """Decimal input restricted to whole packs, with ``422 invalid_quantity``.

    DRF normally converts field errors into a generic ``validation_error``.
    Raising our domain error directly preserves the documented stable code for
    missing, non-numeric, fractional, zero and negative quantities.
    """

    def __init__(
        self,
        *,
        allow_negative: bool = False,
        allow_zero: bool = False,
        **kwargs: Any,
    ) -> None:
        self.allow_negative = allow_negative
        self.allow_zero = allow_zero
        kwargs.setdefault("max_digits", 14)
        kwargs.setdefault("decimal_places", 3)
        super().__init__(**kwargs)

    def run_validation(self, data: Any = serializers.empty) -> Any:
        try:
            value = super().run_validation(data)
        except serializers.ValidationError:
            message = (
                "Miqdor manfiy bo'lmagan butun pachka bo'lishi kerak"
                if self.allow_zero
                else "Miqdor musbat butun pachka bo'lishi kerak"
            )
            raise InvalidQuantity(
                message,
                details={"field": self.field_name},
            ) from None
        return validate_whole_quantity(
            value,
            field="Miqdor",
            error_field=self.field_name or "quantity",
            allow_negative=self.allow_negative,
            allow_zero=self.allow_zero,
        )


class PackSizeField(serializers.IntegerField):
    """Positive whole number of items inside one pack (``pack_size >= 1``)."""

    def __init__(self, **kwargs: Any) -> None:
        kwargs.pop("min_value", None)
        super().__init__(**kwargs)

    def run_validation(self, data: Any = serializers.empty) -> Any:
        if data is serializers.empty:
            return super().run_validation(data)
        message = "pachka hajmi musbat butun son bo'lishi kerak"
        if isinstance(data, bool) or data is None:
            raise InvalidQuantity(message, details={"field": self.field_name})
        try:
            parsed = Decimal(str(data).strip())
        except (InvalidOperation, ValueError, AttributeError):
            raise InvalidQuantity(message, details={"field": self.field_name}) from None
        if not parsed.is_finite() or parsed != parsed.to_integral_value() or parsed < 1:
            raise InvalidQuantity(message, details={"field": self.field_name})
        return int(parsed)
