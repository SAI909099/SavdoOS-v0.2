"""Pricing engine and money arithmetic: BR-MON-*, BR-PRC-*."""

import random
from decimal import Decimal

import pytest

from core.errors import InvalidQuantity, PriceMissing, ValidationError
from sales.pricing import (
    ZERO,
    Discount,
    compute_line,
    compute_sale_total,
    parse_discount,
    resolve_price,
    round_money,
)
from tests.helpers_sales import make_product, make_tenant

pytestmark = pytest.mark.django_db


def test_round_money_uses_half_up() -> None:
    assert round_money(Decimal("499.995")) == Decimal("500.00")
    assert round_money(Decimal("499.994")) == Decimal("499.99")


def test_parse_discount_normalises_inputs() -> None:
    assert parse_discount(None) == Discount()
    assert parse_discount({}) == Discount()
    assert parse_discount({"type": "none", "value": "10"}) == Discount()
    assert parse_discount({"type": "amount", "value": "1000"}) == Discount(
        type="amount",
        value=Decimal("1000.00"),
    )
    assert parse_discount({"type": "percent", "value": "5"}) == Discount(
        type="percent",
        value=Decimal("5.00"),
    )
    assert parse_discount({"type": "percent", "value": "0"}) == Discount()


@pytest.mark.parametrize(
    "raw",
    [
        {"type": "bogus", "value": "5"},
        {"type": "percent", "value": "101"},
        {"type": "amount", "value": "-1"},
        {"type": "amount", "value": "abc"},
        {"type": "amount", "value": "NaN"},
    ],
)
def test_parse_discount_rejects_invalid_inputs(raw: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        parse_discount(raw)


def test_percentage_discount_rounding_is_exact() -> None:
    # 5% of 499 999 -> 24 999.95 exactly (BR-MON-03)
    line_totals = compute_line(
        Decimal("1"), Decimal("499999.00"), Discount("percent", Decimal("5"))
    )
    assert line_totals.gross_amount == Decimal("499999.00")
    assert line_totals.discount_amount == Decimal("24999.95")
    assert line_totals.line_total == Decimal("474999.05")


def test_line_gross_for_whole_packs() -> None:
    totals = compute_line(Decimal("2"), Decimal("333.33"))
    assert totals.gross_amount == Decimal("666.66")
    assert totals.line_total == Decimal("666.66")
    assert totals.discount_amount == ZERO


def test_fractional_pack_quantities_are_rejected() -> None:
    owner, shop = make_tenant("Baraka")
    product = make_product(shop, owner, "Shakar", stock="0")
    for raw in ("0.1", "1.5", "2.333"):
        with pytest.raises(InvalidQuantity) as exc_info:
            compute_line(Decimal(raw), Decimal("1000.00"))
        assert exc_info.value.code == "invalid_quantity"
        with pytest.raises(InvalidQuantity) as exc_info:
            resolve_price(product, Decimal(raw), "retail")
        assert exc_info.value.code == "invalid_quantity"


def test_discount_equal_to_base_is_allowed_and_total_is_zero() -> None:
    totals = compute_line(Decimal("2"), Decimal("1000.00"), Discount("amount", Decimal("2000")))
    assert totals.discount_amount == Decimal("2000.00")
    assert totals.line_total == ZERO


def test_discount_above_base_is_rejected() -> None:
    with pytest.raises(ValidationError):
        compute_line(Decimal("1"), Decimal("1000.00"), Discount("amount", Decimal("1000.01")))
    with pytest.raises(ValidationError):
        compute_sale_total([Decimal("1000.00")], Discount("amount", Decimal("1000.01")))
    with pytest.raises(ValidationError):
        compute_line(Decimal("1"), Decimal("1000.00"), Discount("percent", Decimal("100.01")))


def test_zero_and_negative_quantities_are_rejected() -> None:
    with pytest.raises(ValidationError):
        compute_line(ZERO, Decimal("1000.00"))
    with pytest.raises(ValidationError):
        compute_line(Decimal("-1"), Decimal("1000.00"))


def test_line_and_sale_discounts_stack_on_post_discount_base() -> None:
    first = compute_line(Decimal("2"), Decimal("10000.00"), Discount("percent", Decimal("10")))
    second = compute_line(Decimal("1"), Decimal("5000.00"), Discount("amount", Decimal("500")))
    assert first.line_total == Decimal("18000.00")
    assert second.line_total == Decimal("4500.00")
    # Sale-level 5% is computed on 22500.00 -> 1125.00
    sale = compute_sale_total(
        [first.line_total, second.line_total],
        Discount("percent", Decimal("5")),
    )
    assert sale.subtotal == Decimal("22500.00")
    assert sale.sale_discount_amount == Decimal("1125.00")
    assert sale.total_amount == Decimal("21375.00")


def test_resolve_price_priority_and_tier_boundary() -> None:
    owner, shop = make_tenant("Baraka")
    product = make_product(
        shop,
        owner,
        "Shakar",
        cost="8000.00",
        retail="10000.00",
        wholesale="9000.00",
        stock="0",
        tiers=[(5, "8500.00"), (10, "8000.00")],
    )

    assert resolve_price(product, Decimal("1"), "retail") == (Decimal("10000.00"), "retail")
    assert resolve_price(product, Decimal("1"), "wholesale") == (Decimal("9000.00"), "wholesale")
    assert resolve_price(product, Decimal("5"), "tier") == (Decimal("8500.00"), "tier")
    assert resolve_price(product, Decimal("9"), "tier") == (Decimal("8500.00"), "tier")
    assert resolve_price(product, Decimal("10"), "tier") == (Decimal("8000.00"), "tier")
    # One pack below the first boundary has no tier -> falls back to wholesale.
    assert resolve_price(product, Decimal("4"), "tier") == (Decimal("9000.00"), "wholesale")
    assert resolve_price(
        product,
        Decimal("1"),
        "custom",
        Decimal("7777.77"),
    ) == (Decimal("7777.77"), "custom")


def test_resolve_price_missing_prices_raise_price_missing() -> None:
    owner, shop = make_tenant("Baraka")
    product = make_product(
        shop,
        owner,
        "Narxsiz",
        cost="0.00",
        retail="0.00",
        wholesale="0.00",
        stock="0",
    )
    for mode in ("retail", "wholesale", "tier"):
        with pytest.raises(PriceMissing) as exc_info:
            resolve_price(product, Decimal("1"), mode)
        assert exc_info.value.code == "price_missing"

    with pytest.raises(PriceMissing):
        resolve_price(product, Decimal("1"), "custom", None)

    with pytest.raises(ValidationError):
        resolve_price(product, Decimal("1"), "bogus")


def test_tier_without_wholesale_fallback_raises_price_missing() -> None:
    owner, shop = make_tenant("Baraka")
    product = make_product(
        shop,
        owner,
        "Ulgurjisiz",
        retail="10000.00",
        wholesale="0.00",
        stock="0",
        tiers=[(5, "8500.00")],
    )
    with pytest.raises(PriceMissing):
        resolve_price(product, Decimal("1"), "tier")


def test_thousand_random_carts_never_mismatch() -> None:
    """Property test: totals are always sum(line totals) - sale discount, never negative."""
    rng = random.Random(2026)
    quantities = [
        Decimal("1"),
        Decimal("2"),
        Decimal("3"),
        Decimal("5"),
        Decimal("10"),
    ]
    for _ in range(1000):
        line_totals: list[Decimal] = []
        for _line in range(rng.randint(1, 5)):
            quantity = rng.choice(quantities)
            price = round_money(Decimal(rng.randint(1, 50_000_000)) / Decimal("100"))
            gross = round_money(quantity * price)
            discount_type = rng.choice(["none", "amount", "percent"])
            if discount_type == "amount":
                max_cents = int(gross * 100)
                value = (
                    round_money(Decimal(rng.randint(0, max_cents)) / Decimal("100"))
                    if max_cents > 0
                    else ZERO
                )
                if value == ZERO:
                    discount_type = "none"
            elif discount_type == "percent":
                value = round_money(Decimal(rng.randint(0, 10_000)) / Decimal("100"))
            else:
                value = ZERO

            totals = compute_line(quantity, price, Discount(discount_type, value))
            assert totals.gross_amount == gross
            if discount_type == "percent":
                expected_discount = round_money(gross * value / Decimal("100"))
            elif discount_type == "amount":
                expected_discount = value
            else:
                expected_discount = ZERO
            assert totals.discount_amount == expected_discount
            assert totals.line_total == gross - expected_discount
            assert totals.line_total >= ZERO
            line_totals.append(totals.line_total)

        subtotal = round_money(sum(line_totals, ZERO))
        sale_discount_type = rng.choice(["none", "amount", "percent"])
        if sale_discount_type == "percent":
            sale_value = round_money(Decimal(rng.randint(0, 10_000)) / Decimal("100"))
            expected_sale_discount = round_money(subtotal * sale_value / Decimal("100"))
        elif sale_discount_type == "amount":
            max_cents = int(subtotal * 100)
            sale_value = (
                round_money(Decimal(rng.randint(0, max_cents)) / Decimal("100"))
                if max_cents > 0
                else ZERO
            )
            expected_sale_discount = sale_value
        else:
            sale_value = ZERO
            expected_sale_discount = ZERO

        sale = compute_sale_total(
            line_totals,
            Discount(sale_discount_type, sale_value),
        )
        assert sale.subtotal == subtotal
        assert sale.sale_discount_amount == expected_sale_discount
        assert sale.total_amount == subtotal - expected_sale_discount
        assert sale.total_amount == round_money(sum(line_totals, ZERO)) - expected_sale_discount
        assert sale.total_amount >= ZERO
