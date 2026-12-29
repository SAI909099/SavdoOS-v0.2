"""Pure pricing and total arithmetic (BR-MON-*, BR-PRC-*, BR-SAL-05).

Every function here is deterministic and side-effect free so it can be property-tested
with thousands of carts without touching the database.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

from catalog.models import Product
from core.errors import InvalidQuantity, PriceMissing, ValidationError

ZERO = Decimal("0")
ONE_HUNDRED = Decimal("100")
MONEY_QUANT = Decimal("0.01")
MAX_MONEY = Decimal("999999999999.99")
MAX_QUANTITY = Decimal("1000000")
PRICING_MODES = ("retail", "wholesale", "tier", "custom")
DISCOUNT_TYPES = ("none", "amount", "percent")


@dataclass(frozen=True)
class Discount:
    type: str = "none"
    value: Decimal = ZERO


@dataclass(frozen=True)
class LineTotals:
    gross_amount: Decimal
    discount_type: str
    discount_value: Decimal
    discount_amount: Decimal
    line_total: Decimal


@dataclass(frozen=True)
class SaleTotals:
    subtotal: Decimal
    discount_type: str
    discount_value: Decimal
    sale_discount_amount: Decimal
    total_amount: Decimal


def round_money(value: Decimal) -> Decimal:
    """ROUND_HALF_UP to 2 decimals, the only rounding used for money (BR-MON-02)."""
    return value.quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)


def _check_money(value: Decimal, field: str) -> Decimal:
    if not value.is_finite():
        raise ValidationError(f"{field} noto'g'ri")
    rounded = round_money(value)
    if rounded < ZERO:
        raise ValidationError(f"{field} manfiy bo'lishi mumkin emas")
    if rounded > MAX_MONEY:
        raise ValidationError(f"{field} juda katta")
    return rounded


def parse_discount(raw: Any) -> Discount:
    """Normalise an API discount object ``{type, value}`` into a validated Discount."""
    if raw is None:
        return Discount()
    if not isinstance(raw, Mapping):
        raise ValidationError("Chegirma formati noto'g'ri")
    discount_type = str(raw.get("type") or "none")
    if discount_type not in DISCOUNT_TYPES:
        raise ValidationError("Chegirma turi noto'g'ri")
    if discount_type == "none":
        return Discount()

    raw_value = raw.get("value", ZERO)
    if raw_value is None or raw_value == "":
        raw_value = ZERO
    try:
        value = Decimal(str(raw_value))
    except (InvalidOperation, ValueError):
        raise ValidationError("Chegirma qiymati noto'g'ri") from None
    if not value.is_finite():
        raise ValidationError("Chegirma qiymati noto'g'ri")
    value = round_money(value)
    if value < ZERO:
        raise ValidationError("Chegirma manfiy bo'lishi mumkin emas")
    if discount_type == "percent" and value > ONE_HUNDRED:
        raise ValidationError("Foiz chegirma 100 dan oshmasligi kerak")
    if discount_type == "amount" and value > MAX_MONEY:
        raise ValidationError("Chegirma summasi juda katta")
    if value == ZERO:
        return Discount()
    return Discount(type=discount_type, value=value)


def _discount_amount(base: Decimal, discount: Discount, *, label: str) -> Decimal:
    if discount.type == "none":
        return ZERO
    if discount.type == "amount":
        amount = round_money(discount.value)
    elif discount.type == "percent":
        amount = round_money(base * discount.value / ONE_HUNDRED)
    else:  # pragma: no cover - parse_discount guards this
        raise ValidationError("Chegirma turi noto'g'ri")
    # BR-MON-04: a discount can never make a line or a sale negative.
    if amount > base:
        raise ValidationError(f"{label} chegirma asosiy summadan katta bo'lishi mumkin emas")
    return amount


def _check_whole_quantity(quantity: Decimal) -> None:
    if quantity != quantity.to_integral_value():
        raise InvalidQuantity(
            "Miqdor musbat butun pachka bo'lishi kerak",
            details={"field": "quantity"},
        )
    if quantity > MAX_QUANTITY:
        raise ValidationError("Miqdor juda katta")


def compute_line(
    quantity: Decimal,
    unit_price: Decimal,
    discount: Discount | None = None,
) -> LineTotals:
    """Gross, line discount and net line total for one cart line (whole packs)."""
    if quantity <= ZERO:
        raise InvalidQuantity(
            "Miqdor musbat butun pachka bo'lishi kerak",
            details={"field": "quantity"},
        )
    _check_whole_quantity(quantity)
    price = _check_money(unit_price, "Narx")
    discount = discount or Discount()
    gross = _check_money(quantity * price, "Qator summasi")
    discount_amount = _discount_amount(gross, discount, label="Qator")
    line_total = gross - discount_amount
    return LineTotals(
        gross_amount=gross,
        discount_type=discount.type,
        discount_value=discount.value,
        discount_amount=discount_amount,
        line_total=line_total,
    )


def compute_sale_total(
    line_totals: Iterable[Decimal],
    discount: Discount | None = None,
) -> SaleTotals:
    """Apply the sale-level discount to the post-line-discount base (BR-SAL-05)."""
    discount = discount or Discount()
    subtotal = round_money(sum(line_totals, ZERO))
    if subtotal < ZERO:
        raise ValidationError("Sotuv summasi manfiy bo'lishi mumkin emas")
    if subtotal > MAX_MONEY:
        raise ValidationError("Sotuv summasi juda katta")
    discount_amount = _discount_amount(subtotal, discount, label="Sotuv")
    total = subtotal - discount_amount
    if total < ZERO:  # defensive floor per BR-SAL-05
        total = ZERO
    return SaleTotals(
        subtotal=subtotal,
        discount_type=discount.type,
        discount_value=discount.value,
        sale_discount_amount=discount_amount,
        total_amount=total,
    )


def resolve_price(
    product: Product,
    quantity: Decimal,
    mode: str,
    custom_price: Decimal | None = None,
) -> tuple[Decimal, str]:
    """Resolve the line price and the price-source mode that must be snapshotted.

    Priority per BR-PRC-02: custom (permission checked by caller) -> tier (line
    quantity only) -> wholesale -> retail. A tier miss falls back to wholesale.
    Returns ``(unit_price, resolved_pricing_mode)``.
    """
    if mode not in PRICING_MODES:
        raise ValidationError("Narx turi noto'g'ri")
    if quantity <= ZERO:
        raise InvalidQuantity(
            "Miqdor musbat butun pachka bo'lishi kerak",
            details={"field": "quantity"},
        )
    _check_whole_quantity(quantity)

    if mode == "custom":
        if custom_price is None:
            raise PriceMissing(
                "Qo'lda narx kiritilishi kerak",
                details={"product_id": str(product.id), "pricing_mode": "custom"},
            )
        return _check_money(custom_price, "Narx"), "custom"

    if mode == "tier":
        tiers = [
            tier for tier in product.price_tiers.all() if Decimal(tier.min_quantity) <= quantity
        ]
        if tiers:
            best = max(tiers, key=lambda tier: tier.min_quantity)
            if best.price <= ZERO:
                raise PriceMissing(
                    "Pog'ona narxi belgilanmagan",
                    details={"product_id": str(product.id), "pricing_mode": "tier"},
                )
            return _check_money(best.price, "Narx"), "tier"
        # No tier reached: fall through to wholesale price.
        if product.wholesale_price > ZERO:
            return _check_money(product.wholesale_price, "Narx"), "wholesale"
        raise PriceMissing(
            details={"product_id": str(product.id), "pricing_mode": "tier"},
        )

    if mode == "wholesale":
        if product.wholesale_price <= ZERO:
            raise PriceMissing(
                "Ulgurji narx belgilanmagan",
                details={"product_id": str(product.id), "pricing_mode": "wholesale"},
            )
        return _check_money(product.wholesale_price, "Narx"), "wholesale"

    if product.retail_price <= ZERO:
        raise PriceMissing(
            "Chakana narx belgilanmagan",
            details={"product_id": str(product.id), "pricing_mode": "retail"},
        )
    return _check_money(product.retail_price, "Narx"), "retail"
