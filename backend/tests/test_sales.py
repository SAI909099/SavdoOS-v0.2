"""Sales & payments services: scenarios 1, 2, 3, 4, 8 and financial invariants."""

from datetime import timedelta
from decimal import Decimal
from typing import Any
from uuid import uuid4

import pytest
from django.utils import timezone

from accounts.models import Role
from catalog.services import (
    archive_product,
    create_pack_template,
    create_variant,
    update_product,
)
from core.errors import (
    Conflict,
    CustomerRequired,
    InsufficientStock,
    InvalidQuantity,
    NotFound,
    OverpaymentRejected,
    PermissionDenied,
    PriceMissing,
    ValidationError,
)
from core.models import AppendOnlyError, AuditLog
from customers.services import create_customer
from inventory.models import StockBalance, StockMovement
from inventory.services import create_purchase, default_location
from sales.models import Payment, Sale, SaleItem
from sales.services import (
    add_payment,
    build_receipt,
    create_sale,
    get_sale,
    list_payments,
    list_sales,
    reverse_payment,
)
from tests.factories import make_membership, make_user
from tests.helpers_sales import line, make_product, make_tenant

pytestmark = pytest.mark.django_db


def _customer(shop: Any, owner: Any, name: str = "Aziz Karimov", phone: str = "901234567") -> Any:
    return create_customer(shop, owner, name=name, phone=phone)


def _sell(shop: Any, owner: Any, items: list[dict[str, Any]], **kwargs: Any) -> tuple[Sale, bool]:
    kwargs.setdefault("operation_id", uuid4())
    return create_sale(shop, owner, items=items, **kwargs)


def _invariant(sale: Sale) -> None:
    assert sale.paid_amount + sale.refunded_amount + sale.outstanding == sale.total_amount
    assert sale.outstanding >= Decimal("0")


def test_completed_sale_decreases_stock_once_and_writes_one_movement() -> None:
    owner, shop = make_tenant("Baraka")
    customer = _customer(shop, owner)
    product = make_product(shop, owner, "Shakar", retail="10000.00", stock="10.000")

    sale, dedupe = _sell(shop, owner, [line(product, "3")], customer_id=customer.pk)

    assert dedupe is False
    assert sale.status == Sale.Status.COMPLETED
    year = timezone.localtime(timezone.now()).year
    assert sale.number == f"S-{year}-000001"
    assert sale.total_amount == Decimal("30000.00")
    assert sale.paid_amount == Decimal("0.00")
    assert sale.outstanding == Decimal("30000.00")
    _invariant(sale)

    balance = StockBalance.objects.get(shop=shop, product=product)
    assert balance.quantity == Decimal("7.000")

    movements = StockMovement.objects.filter(
        shop=shop,
        reference_type="sale",
        reference_id=sale.id,
    )
    assert movements.count() == 1
    movement = movements.get()
    assert movement.movement_type == StockMovement.MovementType.SALE
    assert movement.quantity_delta == Decimal("-3.000")
    assert movement.product_id == product.id
    assert movement.location_id == default_location(shop).id
    assert movement.unit_cost == Decimal("8000.00")
    assert movement.created_by_id == owner.id

    item = sale.items.get()
    assert item.product_name == "Shakar"
    assert item.unit_name == "pachka"
    assert item.quantity == Decimal("3.000")
    assert item.unit_price == Decimal("10000.00")


def test_variant_sale_uses_template_stock_and_preserves_pair_snapshot() -> None:
    owner, shop = make_tenant("Baraka")
    product = make_product(shop, owner, "Krossovka", stock="0.000")
    variant = create_variant(shop, product.id, color="Qora")
    template = create_pack_template(
        shop,
        variant.id,
        name="Standart",
        composition=[{"size": 36, "pairs": 2}, {"size": 37, "pairs": 3}],
    )
    create_purchase(
        shop,
        owner,
        items=[
            {
                "product_id": product.id,
                "variant_id": variant.id,
                "pack_template_id": template.id,
                "quantity": Decimal("2"),
                "unit_cost": Decimal("8000.00"),
            }
        ],
    )

    sale, duplicate = _sell(
        shop,
        owner,
        [
            line(
                product,
                "1",
                variant_id=variant.id,
                pack_template_id=template.id,
            )
        ],
        payments=[{"method": "cash", "amount": Decimal("10000.00")}],
    )

    assert duplicate is False
    item = sale.items.get()
    assert item.variant_id == variant.id
    assert item.pack_template_id == template.id
    assert item.pack_size == 5
    assert item.composition_snapshot == [{"size": 36, "pairs": 2}, {"size": 37, "pairs": 3}]

    balance = StockBalance.objects.get(
        shop=shop,
        product=product,
        variant=variant,
        pack_template=template,
    )
    assert balance.quantity == Decimal("1.000")
    assert StockBalance.objects.get(
        shop=shop,
        product=product,
        variant__isnull=True,
        pack_template__isnull=True,
    ).quantity == Decimal("0.000")
    movement = StockMovement.objects.get(reference_id=sale.id)
    assert movement.variant_id == variant.id
    assert movement.pack_template_id == template.id
    assert movement.composition_snapshot == item.composition_snapshot
    receipt = build_receipt(shop, sale)
    assert receipt["items"][0]["composition"] == item.composition_snapshot
    assert item.unit_cost == Decimal("8000.00")
    assert item.pricing_mode == SaleItem.PricingMode.RETAIL
    assert item.line_total == Decimal("10000.00")

    audit = AuditLog.objects.get(shop=shop, action="sale.created", entity_id=sale.id)
    assert audit.actor_id == owner.id
    assert audit.after is not None
    assert audit.after["number"] == sale.number


def test_sale_snapshots_pack_size_and_rejects_fractional_packs() -> None:
    owner, shop = make_tenant("Baraka")
    product = make_product(
        shop,
        owner,
        "Shakar",
        retail="10000.00",
        stock="10.000",
        pack_size=10,
    )

    for raw in ("0.1", "0.5", "1.5", "2.333"):
        with pytest.raises(InvalidQuantity) as exc_info:
            _sell(shop, owner, [line(product, raw)])
        assert exc_info.value.code == "invalid_quantity"
        assert exc_info.value.details == {"field": "quantity"}
    assert Sale.objects.filter(shop=shop).count() == 0
    assert StockMovement.objects.filter(shop=shop).count() == 1  # initial purchase only
    assert StockBalance.objects.get(shop=shop, product=product).quantity == Decimal("10.000")

    sale, _ = _sell(
        shop,
        owner,
        [line(product, "2")],
        payments=[{"method": "cash", "amount": Decimal("20000.00")}],
    )
    item = sale.items.get()
    assert item.pack_size == 10
    assert item.unit_name == "pachka"
    assert item.quantity == Decimal("2.000")
    receipt_item = build_receipt(shop, get_sale(shop, sale.id))["items"][0]
    assert receipt_item["pack_size"] == 10
    assert receipt_item["quantity"] == "2.000"

    # Future pack changes never rewrite historical snapshots (BR-HIS-01).
    update_product(shop, owner, product.id, data={"pack_size": 12})
    reloaded = get_sale(shop, sale.id)
    assert reloaded.items.get().pack_size == 10
    assert build_receipt(shop, reloaded)["items"][0]["pack_size"] == 10


def test_duplicate_sale_request_is_idempotent() -> None:
    owner, shop = make_tenant("Baraka")
    product = make_product(shop, owner, "Shakar", retail="10000.00", stock="10.000")
    operation_id = uuid4()

    first, first_dedupe = create_sale(
        shop,
        owner,
        operation_id=operation_id,
        items=[line(product, "1")],
        payments=[{"method": "cash", "amount": Decimal("10000.00")}],
    )
    second, second_dedupe = create_sale(
        shop,
        owner,
        operation_id=operation_id,
        items=[line(product, "5")],
        payments=[{"method": "card", "amount": Decimal("1.00")}],
    )

    assert first_dedupe is False
    assert second_dedupe is True
    assert second.pk == first.pk
    assert second.total_amount == first.total_amount
    assert Sale.objects.filter(shop=shop).count() == 1
    assert Payment.objects.filter(shop=shop, sale=first).count() == 1
    assert StockMovement.objects.filter(shop=shop, reference_type="sale").count() == 1
    assert StockBalance.objects.get(shop=shop, product=product).quantity == Decimal("9.000")


def test_partial_payment_exact_outstanding_and_invariant() -> None:
    owner, shop = make_tenant("Baraka")
    customer = _customer(shop, owner)
    product = make_product(shop, owner, "Shakar", retail="10000.00", stock="20.000")

    sale, _ = _sell(
        shop,
        owner,
        [line(product, "5")],
        customer_id=customer.pk,
        payments=[{"method": "cash", "amount": Decimal("20000.00")}],
    )
    assert sale.total_amount == Decimal("50000.00")
    assert sale.paid_amount == Decimal("20000.00")
    assert sale.outstanding == Decimal("30000.00")
    _invariant(sale)

    sale, dedupe = add_payment(
        shop,
        owner,
        sale.pk,
        operation_id=uuid4(),
        method="card",
        amount=Decimal("10000.00"),
    )
    assert dedupe is False
    assert sale.paid_amount == Decimal("30000.00")
    assert sale.outstanding == Decimal("20000.00")
    _invariant(sale)


def test_multiple_payments_and_overpayment_rejected() -> None:
    owner, shop = make_tenant("Baraka")
    customer = _customer(shop, owner)
    product = make_product(shop, owner, "Shakar", retail="10000.00", stock="20.000")

    sale, _ = _sell(
        shop,
        owner,
        [line(product, "5")],
        customer_id=customer.pk,
        payments=[
            {"method": "cash", "amount": Decimal("25000.00")},
            {"method": "card", "amount": Decimal("15000.00")},
        ],
    )
    assert sale.paid_amount == Decimal("40000.00")
    assert sale.outstanding == Decimal("10000.00")
    _invariant(sale)
    assert list(sale.payments.values_list("method", flat=True)) == ["cash", "card"]

    with pytest.raises(OverpaymentRejected) as exc_info:
        add_payment(
            shop,
            owner,
            sale.pk,
            operation_id=uuid4(),
            method="cash",
            amount=Decimal("10000.01"),
        )
    assert exc_info.value.code == "overpayment_rejected"
    assert Payment.objects.filter(sale=sale).count() == 2
    refreshed = get_sale(shop, sale.pk)
    assert refreshed.paid_amount == Decimal("40000.00")
    _invariant(refreshed)


def test_initial_overpayment_is_rejected_without_side_effects() -> None:
    owner, shop = make_tenant("Baraka")
    product = make_product(shop, owner, "Shakar", retail="10000.00", stock="10.000")
    with pytest.raises(OverpaymentRejected) as exc_info:
        _sell(
            shop,
            owner,
            [line(product, "1")],
            payments=[{"method": "cash", "amount": Decimal("10000.01")}],
        )
    assert exc_info.value.code == "overpayment_rejected"
    assert Sale.objects.filter(shop=shop).count() == 0
    assert StockBalance.objects.get(shop=shop, product=product).quantity == Decimal("10.000")


def test_customer_required_when_sale_creates_debt() -> None:
    owner, shop = make_tenant("Baraka")
    product = make_product(shop, owner, "Shakar", retail="10000.00", stock="10.000")

    with pytest.raises(CustomerRequired) as exc_info:
        _sell(shop, owner, [line(product, "2")])
    assert exc_info.value.code == "customer_required"
    assert Sale.objects.filter(shop=shop).count() == 0

    # Fully paid sale does not need a customer.
    paid_sale, _ = _sell(
        shop,
        owner,
        [line(product, "1")],
        payments=[{"method": "cash", "amount": Decimal("10000.00")}],
    )
    assert paid_sale.customer_id is None
    assert paid_sale.outstanding == Decimal("0.00")


def test_sale_preserves_snapshots_after_product_changes() -> None:
    owner, shop = make_tenant("Baraka")
    product = make_product(
        shop,
        owner,
        "Shakar",
        retail="10000.00",
        cost="8000.00",
        stock="10.000",
    )
    customer = _customer(shop, owner)
    sale, _ = _sell(shop, owner, [line(product, "2")], customer_id=customer.pk)

    update_product(
        shop,
        owner,
        product.pk,
        data={
            "name": "Yangi nom",
            "retail_price": Decimal("12345.00"),
            "cost_price": Decimal("9500.00"),
        },
    )
    product.refresh_from_db()
    assert product.name == "Yangi nom"

    sale = get_sale(shop, sale.pk)
    item = sale.items.get()
    assert item.product_name == "Shakar"
    assert item.unit_name == "pachka"
    assert item.unit_price == Decimal("10000.00")
    assert item.unit_cost == Decimal("8000.00")
    assert item.pricing_mode == "retail"
    assert item.line_total == Decimal("20000.00")
    receipt = build_receipt(shop, sale)
    assert receipt["items"][0]["product_name"] == "Shakar"
    assert receipt["items"][0]["unit_price"] == "10000.00"
    assert receipt["total_amount"] == "20000.00"


def test_sale_numbers_are_gap_free_and_failed_sale_does_not_consume_number() -> None:
    owner, shop = make_tenant("Baraka")
    product = make_product(shop, owner, "Shakar", retail="10000.00", stock="10.000")
    year = timezone.localtime(timezone.now()).year

    first, _ = _sell(
        shop,
        owner,
        [line(product, "1")],
        payments=[{"method": "cash", "amount": Decimal("10000.00")}],
    )
    with pytest.raises(InsufficientStock):
        _sell(
            shop,
            owner,
            [line(product, "999")],
            payments=[{"method": "cash", "amount": Decimal("9990000.00")}],
        )
    second, _ = _sell(
        shop,
        owner,
        [line(product, "1")],
        payments=[{"method": "cash", "amount": Decimal("10000.00")}],
    )
    assert first.number == f"S-{year}-000001"
    assert second.number == f"S-{year}-000002"

    owner_b, shop_b = make_tenant("Boshqa")
    product_b = make_product(shop_b, owner_b, "Tuz", retail="5000.00", stock="5.000")
    other_shop_sale, _ = _sell(
        shop_b,
        owner_b,
        [line(product_b, "1")],
        payments=[{"method": "cash", "amount": Decimal("5000.00")}],
    )
    assert other_shop_sale.number == f"S-{year}-000001"


def test_oversell_is_rejected_without_side_effects() -> None:
    owner, shop = make_tenant("Baraka")
    customer = _customer(shop, owner)
    product = make_product(shop, owner, "Shakar", retail="10000.00", stock="2.000")

    with pytest.raises(InsufficientStock) as exc_info:
        _sell(shop, owner, [line(product, "3")], customer_id=customer.pk)
    assert exc_info.value.code == "insufficient_stock"
    assert exc_info.value.details["product_id"] == str(product.id)
    assert Decimal(exc_info.value.details["requested"]) == Decimal("3")
    assert Decimal(exc_info.value.details["available"]) == Decimal("2")

    assert Sale.objects.filter(shop=shop).count() == 0
    assert StockMovement.objects.filter(shop=shop, movement_type="sale").count() == 0
    assert StockBalance.objects.get(shop=shop, product=product).quantity == Decimal("2.000")


def test_duplicate_product_lines_aggregate_stock_check() -> None:
    owner, shop = make_tenant("Baraka")
    customer = _customer(shop, owner)
    product = make_product(shop, owner, "Shakar", retail="10000.00", stock="5.000")

    with pytest.raises(InsufficientStock) as exc_info:
        _sell(shop, owner, [line(product, "3"), line(product, "3")], customer_id=customer.pk)
    assert Decimal(exc_info.value.details["requested"]) == Decimal("6")
    assert Decimal(exc_info.value.details["available"]) == Decimal("5")
    assert Sale.objects.filter(shop=shop).count() == 0
    assert StockBalance.objects.get(shop=shop, product=product).quantity == Decimal("5.000")

    sale, _ = _sell(
        shop,
        owner,
        [line(product, "2"), line(product, "2")],
        payments=[{"method": "cash", "amount": Decimal("40000.00")}],
    )
    assert sale.items.count() == 2
    assert StockMovement.objects.filter(shop=shop, reference_id=sale.id).count() == 2
    assert StockBalance.objects.get(shop=shop, product=product).quantity == Decimal("1.000")


def test_invalid_lines_and_products_are_rejected() -> None:
    owner, shop = make_tenant("Baraka")
    product = make_product(shop, owner, "Shakar", retail="10000.00", stock="10.000")

    with pytest.raises(ValidationError):
        _sell(shop, owner, [line(product, "0")])
    with pytest.raises(ValidationError):
        _sell(shop, owner, [line(product, "-1")])
    with pytest.raises(ValidationError):
        _sell(shop, owner, [])

    owner_b, shop_b = make_tenant("Boshqa")
    foreign_product = make_product(shop_b, owner_b, "Tuz", stock="5.000")
    with pytest.raises(NotFound):
        _sell(shop, owner, [line(foreign_product, "1")])

    archive_product(shop, owner, product.pk)
    with pytest.raises(ValidationError):
        _sell(shop, owner, [line(product, "1")])


def test_below_cost_sale_is_allowed_and_audited() -> None:
    owner, shop = make_tenant("Baraka")
    product = make_product(
        shop,
        owner,
        "Shakar",
        cost="8000.00",
        retail="5000.00",
        stock="5.000",
    )
    sale, _ = _sell(
        shop,
        owner,
        [line(product, "2")],
        payments=[{"method": "cash", "amount": Decimal("10000.00")}],
    )
    assert sale.total_amount == Decimal("10000.00")
    audit = AuditLog.objects.get(shop=shop, action="sale.below_cost", entity_id=product.id)
    assert audit.actor_id == owner.id
    assert audit.after is not None
    assert audit.after["sale_id"] == str(sale.id)
    assert audit.after["delta"] == "6000.00"

    # A discount that pushes an otherwise profitable line below cost is also audited.
    product2 = make_product(
        shop,
        owner,
        "Tuz",
        cost="8000.00",
        retail="10000.00",
        stock="5.000",
    )
    discounted, _ = _sell(
        shop,
        owner,
        [
            line(
                product2,
                "2",
                discount={"type": "amount", "value": Decimal("5000.00")},
            )
        ],
        payments=[{"method": "cash", "amount": Decimal("15000.00")}],
    )
    audit2 = AuditLog.objects.get(
        shop=shop,
        action="sale.below_cost",
        entity_id=product2.id,
        after__sale_id=str(discounted.id),
    )
    assert audit2.after is not None
    assert audit2.after["delta"] == "1000.00"


def test_custom_price_requires_permission() -> None:
    owner, shop = make_tenant("Baraka")
    product = make_product(shop, owner, "Shakar", retail="10000.00", stock="10.000")
    cashier = make_user(first_name="Kassir")
    make_membership(shop=shop, user=cashier, role=Role.CASHIER)

    with pytest.raises(PermissionDenied) as exc_info:
        create_sale(
            shop,
            cashier,
            operation_id=uuid4(),
            items=[
                line(product, "1", pricing_mode="custom", custom_price=Decimal("7000.00")),
            ],
        )
    assert exc_info.value.code == "permission_denied"
    assert Sale.objects.filter(shop=shop).count() == 0

    # Without a permission-gated feature the cashier can still sell at retail.
    cashier_sale, _ = create_sale(
        shop,
        cashier,
        operation_id=uuid4(),
        items=[line(product, "1", pricing_mode="retail")],
        payments=[{"method": "cash", "amount": Decimal("10000.00")}],
    )
    assert cashier_sale.created_by_id == cashier.id

    custom_sale, _ = _sell(
        shop,
        owner,
        [line(product, "1", pricing_mode="custom", custom_price=Decimal("7777.77"))],
        payments=[{"method": "cash", "amount": Decimal("7777.77")}],
    )
    custom_item = custom_sale.items.get()
    assert custom_item.pricing_mode == "custom"
    assert custom_item.unit_price == Decimal("7777.77")

    with pytest.raises(PriceMissing) as missing_info:
        _sell(shop, owner, [line(product, "1", pricing_mode="custom")])
    assert missing_info.value.code == "price_missing"


def test_tier_and_wholesale_fallback_snapshot_resolved_mode() -> None:
    owner, shop = make_tenant("Baraka")
    product = make_product(
        shop,
        owner,
        "Shakar",
        retail="10000.00",
        wholesale="9000.00",
        stock="20.000",
        tiers=[(3, "8500.00")],
    )
    at_tier, _ = _sell(
        shop,
        owner,
        [line(product, "3", pricing_mode="tier")],
        payments=[{"method": "cash", "amount": Decimal("25500.00")}],
    )
    item = at_tier.items.get()
    assert item.pricing_mode == "tier"
    assert item.unit_price == Decimal("8500.00")

    below_tier, _ = _sell(
        shop,
        owner,
        [line(product, "2", pricing_mode="tier")],
        payments=[{"method": "cash", "amount": Decimal("18000.00")}],
    )
    fallback_item = below_tier.items.get()
    assert fallback_item.pricing_mode == "wholesale"
    assert fallback_item.unit_price == Decimal("9000.00")


def test_line_and_sale_discounts_are_stored_and_stacked() -> None:
    owner, shop = make_tenant("Baraka")
    product = make_product(shop, owner, "Shakar", retail="10000.00", stock="10.000")
    sale, _ = _sell(
        shop,
        owner,
        [
            line(
                product,
                "2",
                discount={"type": "amount", "value": Decimal("1000.00")},
            )
        ],
        sale_discount={"type": "percent", "value": Decimal("5")},
        payments=[{"method": "cash", "amount": Decimal("18050.00")}],
    )
    assert sale.subtotal == Decimal("19000.00")
    assert sale.line_discount_amount == Decimal("1000.00")
    assert sale.sale_discount_type == "percent"
    assert sale.sale_discount_value == Decimal("5.00")
    assert sale.sale_discount_amount == Decimal("950.00")
    assert sale.total_amount == Decimal("18050.00")
    item = sale.items.get()
    assert item.gross_amount == Decimal("20000.00")
    assert item.discount_type == "amount"
    assert item.discount_value == Decimal("1000.00")
    assert item.discount_amount == Decimal("1000.00")
    assert item.line_total == Decimal("19000.00")
    assert AuditLog.objects.filter(shop=shop, action="sale.discount_applied").exists()


def test_discounts_cannot_exceed_base() -> None:
    owner, shop = make_tenant("Baraka")
    product = make_product(shop, owner, "Shakar", retail="10000.00", stock="10.000")
    with pytest.raises(ValidationError):
        _sell(
            shop,
            owner,
            [line(product, "1", discount={"type": "amount", "value": Decimal("10000.01")})],
            payments=[{"method": "cash", "amount": Decimal("1.00")}],
        )
    with pytest.raises(ValidationError):
        _sell(
            shop,
            owner,
            [line(product, "1")],
            sale_discount={"type": "percent", "value": Decimal("101")},
        )
    assert Sale.objects.filter(shop=shop).count() == 0


def test_payment_reversal_is_append_only_and_updates_balance() -> None:
    owner, shop = make_tenant("Baraka")
    sale, _ = _sell(
        shop,
        owner,
        [line(make_product(shop, owner, "Shakar", retail="10000.00", stock="5.000"), "3")],
        payments=[{"method": "cash", "amount": Decimal("30000.00")}],
    )
    payment = sale.payments.get()
    assert sale.paid_amount == Decimal("30000.00")
    assert sale.outstanding == Decimal("0.00")

    payment.amount = Decimal("1000.00")
    with pytest.raises(AppendOnlyError):
        payment.save()
    with pytest.raises(AppendOnlyError):
        payment.delete()
    payment.refresh_from_db()

    with pytest.raises(ValidationError):
        reverse_payment(shop, owner, payment.pk, reason="   ")

    cashier = make_user()
    make_membership(shop=shop, user=cashier, role=Role.CASHIER)
    with pytest.raises(PermissionDenied):
        reverse_payment(shop, cashier, payment.pk, reason="Xato")

    reversal = reverse_payment(shop, owner, payment.pk, reason="Xato to'lov")
    assert reversal.reversal_of_id == payment.id
    assert reversal.amount == Decimal("30000.00")
    assert reversal.method == "cash"
    assert reversal.reason == "Xato to'lov"
    assert reversal.operation_id != payment.operation_id
    assert reversal.is_reversal is True

    refreshed = get_sale(shop, sale.pk)
    assert refreshed.paid_amount == Decimal("0.00")
    assert refreshed.outstanding == Decimal("30000.00")
    _invariant(refreshed)
    assert Payment.objects.filter(sale=sale).count() == 2
    assert AuditLog.objects.filter(shop=shop, action="payment.reversed").exists()

    with pytest.raises(Conflict) as exc_info:
        reverse_payment(shop, owner, payment.pk, reason="Yana")
    assert exc_info.value.code == "payment_already_reversed"
    with pytest.raises(Conflict) as exc_info:
        reverse_payment(shop, owner, reversal.pk, reason="Yana")
    assert exc_info.value.code == "reversal_not_allowed"


def test_payment_reversal_cross_tenant_is_not_found() -> None:
    owner, shop = make_tenant("Baraka")
    sale, _ = _sell(
        shop,
        owner,
        [line(make_product(shop, owner, "Shakar", retail="10000.00", stock="5.000"), "1")],
        payments=[{"method": "card", "amount": Decimal("10000.00")}],
    )
    payment = sale.payments.get()
    owner_b, shop_b = make_tenant("Boshqa")
    with pytest.raises(NotFound):
        reverse_payment(shop_b, owner_b, payment.pk, reason="Xato")
    assert Payment.objects.filter(sale=sale).count() == 1


def test_reversal_is_rejected_when_it_would_break_paid_plus_refunded_constraint() -> None:
    owner, shop = make_tenant("Baraka")
    customer = _customer(shop, owner)
    product = make_product(shop, owner, "Shakar", retail="10000.00", stock="10.000")
    sale, _ = _sell(
        shop,
        owner,
        [line(product, "2")],
        customer_id=customer.pk,
        payments=[{"method": "cash", "amount": Decimal("15000.00")}],
    )
    payment = sale.payments.get()
    # Simulate a recorded refund of 5 000 (paid 15 000 + refunded 5 000 == total 20 000).
    Sale.objects.filter(pk=sale.pk).update(refunded_amount=Decimal("5000.00"))
    with pytest.raises(Conflict) as exc_info:
        reverse_payment(shop, owner, payment.pk, reason="Xato")
    assert exc_info.value.code == "reversal_rejected"
    refreshed = get_sale(shop, sale.pk)
    assert refreshed.paid_amount == Decimal("15000.00")
    assert refreshed.outstanding == Decimal("0.00")
    _invariant(refreshed)
    assert Payment.objects.filter(sale=sale).count() == 1


def test_add_payment_is_idempotent_and_operation_scoped_to_sale() -> None:
    owner, shop = make_tenant("Baraka")
    customer = _customer(shop, owner)
    product = make_product(shop, owner, "Shakar", retail="10000.00", stock="10.000")
    sale, _ = _sell(shop, owner, [line(product, "3")], customer_id=customer.pk)
    operation_id = uuid4()

    first, dedupe_first = add_payment(
        shop,
        owner,
        sale.pk,
        operation_id=operation_id,
        method="cash",
        amount=Decimal("5000.00"),
    )
    second, dedupe_second = add_payment(
        shop,
        owner,
        sale.pk,
        operation_id=operation_id,
        method="cash",
        amount=Decimal("5000.00"),
    )
    assert dedupe_first is False
    assert dedupe_second is True
    assert second.paid_amount == Decimal("5000.00")
    assert first.pk == second.pk
    assert Payment.objects.filter(sale=sale).count() == 1

    other_sale, _ = _sell(shop, owner, [line(product, "1")], customer_id=customer.pk)
    with pytest.raises(Conflict) as exc_info:
        add_payment(
            shop,
            owner,
            other_sale.pk,
            operation_id=operation_id,
            method="cash",
            amount=Decimal("1000.00"),
        )
    assert exc_info.value.code == "operation_id_conflict"


def test_list_sales_filters_and_tashkent_date_range() -> None:
    owner, shop = make_tenant("Baraka")
    customer = _customer(shop, owner, name="Aziz Karimov")
    product = make_product(shop, owner, "Shakar", retail="10000.00", stock="20.000")
    first, _ = _sell(
        shop,
        owner,
        [line(product, "1")],
        customer_id=customer.pk,
        payments=[{"method": "cash", "amount": Decimal("5000.00")}],
    )
    second, _ = _sell(
        shop,
        owner,
        [line(product, "1")],
        payments=[{"method": "cash", "amount": Decimal("10000.00")}],
    )
    assert list(list_sales(shop)) == [second, first]
    assert [s.pk for s in list_sales(shop, customer_id=customer.pk)] == [first.pk]
    assert [s.pk for s in list_sales(shop, q=first.number)] == [first.pk]
    assert [s.pk for s in list_sales(shop, q="aziz")] == [first.pk]
    assert [s.pk for s in list_sales(shop, status=Sale.Status.COMPLETED)] == [
        second.pk,
        first.pk,
    ]
    assert list(list_sales(shop, status=Sale.Status.RETURNED)) == []

    today = timezone.localtime(timezone.now()).date()
    yesterday = today - timedelta(days=1)
    assert len(list(list_sales(shop, date_from=today.isoformat(), date_to=today.isoformat()))) == 2
    assert (
        list(list_sales(shop, date_from=yesterday.isoformat(), date_to=yesterday.isoformat())) == []
    )

    with pytest.raises(ValidationError):
        list_sales(shop, date_from="not-a-date")
    with pytest.raises(ValidationError):
        list_sales(shop, status="bogus")
    with pytest.raises(ValidationError):
        list_sales(shop, customer_id="not-a-uuid")

    _owner_b, shop_b = make_tenant("Boshqa")
    assert list(list_sales(shop_b)) == []
    assert list(list_payments(shop_b)) == []


def test_list_payments_filters_by_method_and_sale() -> None:
    owner, shop = make_tenant("Baraka")
    customer = _customer(shop, owner)
    product = make_product(shop, owner, "Shakar", retail="10000.00", stock="10.000")
    sale, _ = _sell(
        shop,
        owner,
        [line(product, "3")],
        customer_id=customer.pk,
        payments=[
            {"method": "cash", "amount": Decimal("10000.00")},
            {"method": "card", "amount": Decimal("5000.00")},
        ],
    )
    assert [p.method for p in list_payments(shop, method="cash")] == ["cash"]
    assert next(iter(list_payments(shop, method="card"))).method == "card"
    assert len(list(list_payments(shop, sale_id=sale.pk))) == 2
    assert len(list(list_payments(shop, customer_id=customer.pk))) == 2
    with pytest.raises(ValidationError):
        list_payments(shop, method="cheque")


def test_receipt_payload_contains_printable_fields() -> None:
    owner, shop = make_tenant("Baraka Savdo")
    customer = _customer(shop, owner)
    product = make_product(shop, owner, "Shakar", retail="10000.00", stock="10.000")
    sale, _ = _sell(
        shop,
        owner,
        [line(product, "2", discount={"type": "percent", "value": Decimal("10")})],
        sale_discount={"type": "amount", "value": Decimal("500.00")},
        customer_id=customer.pk,
        payments=[{"method": "cash", "amount": Decimal("10000.00")}],
    )
    receipt = build_receipt(shop, get_sale(shop, sale.pk))
    assert receipt["shop"] == {"name": "Baraka Savdo"}
    assert receipt["number"] == sale.number
    assert receipt["customer"]["name"] == "Aziz Karimov"
    assert receipt["items"][0]["product_name"] == "Shakar"
    assert receipt["items"][0]["quantity"] == "2.000"
    assert receipt["subtotal"] == "18000.00"
    assert receipt["line_discount_amount"] == "2000.00"
    assert receipt["sale_discount_amount"] == "500.00"
    assert receipt["total_amount"] == "17500.00"
    assert receipt["paid_amount"] == "10000.00"
    assert receipt["outstanding"] == "7500.00"
    assert receipt["payments"][0]["method"] == "cash"
    assert receipt["footer"] == "Ichki kvitansiya (fiskal emas)"
    assert receipt["created_at"].endswith("Z")
