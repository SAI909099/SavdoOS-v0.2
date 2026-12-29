"""Inventory services: ledger invariants, purchases, adjustments, low stock."""

from decimal import Decimal
from typing import Any
from uuid import uuid4

import pytest
from django.utils import timezone

from accounts.models import User
from catalog.models import Product
from catalog.services import (
    archive_product,
    create_pack_template,
    create_product,
    create_supplier,
    create_variant,
    update_pack_template,
)
from core.errors import (
    Conflict,
    InsufficientStock,
    InvalidQuantity,
    NotFound,
    OverpaymentRejected,
    ValidationError,
)
from core.models import AppendOnlyError, AuditLog
from inventory.models import Purchase, PurchaseItem, PurchasePayment, StockBalance, StockMovement
from inventory.services import (
    create_adjustment,
    create_purchase,
    get_purchase,
    list_movements,
    list_purchases,
    list_stock,
    low_stock,
    record_purchase_payment,
)
from shops.models import Shop
from shops.services.create_shop import create_shop_with_owner
from tests.factories import make_user

pytestmark = pytest.mark.django_db


def _tenant(name: str) -> tuple[User, Shop]:
    owner = make_user()
    shop = create_shop_with_owner(owner=owner, name=name)
    return owner, shop


def _product(shop: Shop, owner: User, name: str, **overrides: Any) -> Product:
    values: dict[str, Any] = {
        "sku": f"SKU-{name}",
        "barcode": f"BC-{name}",
        "cost_price": Decimal("1000.00"),
        "retail_price": Decimal("1500.00"),
        "wholesale_price": Decimal("1300.00"),
        "min_stock": Decimal("5.000"),
    }
    values.update(overrides)
    return create_product(shop, owner, name=name, **values)


def _line(product: Product, quantity: str, unit_cost: str) -> dict[str, Any]:
    return {
        "product_id": product.id,
        "quantity": Decimal(quantity),
        "unit_cost": Decimal(unit_cost),
    }


def test_new_product_gets_zero_balance_and_appears_in_stock() -> None:
    owner, shop = _tenant("Baraka")
    sugar = _product(shop, owner, "Shakar")

    balance = StockBalance.objects.get(shop=shop, product=sugar)
    assert balance.quantity == Decimal("0.000")
    assert [row.product_id for row in list_stock(shop)] == [sugar.id]


def test_list_stock_hides_archived_products_but_keeps_their_movements() -> None:
    owner, shop = _tenant("Baraka")
    active = _product(shop, owner, "Faol mahsulot")
    archived = _product(shop, owner, "Arxivlangan mahsulot")
    create_purchase(
        shop,
        owner,
        items=[_line(archived, "3", "1000.00")],
    )
    archive_product(shop, owner, archived.id)

    assert [row.product_id for row in list_stock(shop)] == [active.id]
    assert [movement.product_id for movement in list_movements(shop)] == [archived.id]


def test_backfill_zero_balances_migration_covers_existing_products() -> None:
    import importlib

    from django.apps import apps as django_apps

    owner, shop = _tenant("Baraka")
    sugar = _product(shop, owner, "Shakar")
    StockBalance.objects.filter(shop=shop).delete()
    assert not StockBalance.objects.filter(shop=shop).exists()

    migration: Any = importlib.import_module("inventory.migrations.0002_backfill_zero_balances")
    migration.backfill_zero_balances(django_apps, None)
    assert StockBalance.objects.get(shop=shop, product=sugar).quantity == Decimal("0.000")

    migration.backfill_zero_balances(django_apps, None)
    assert StockBalance.objects.filter(shop=shop).count() == 1


def test_purchase_writes_one_movement_per_line_and_updates_balance() -> None:
    owner, shop = _tenant("Baraka")
    sugar = _product(shop, owner, "Shakar")
    salt = _product(shop, owner, "Tuz")
    supplier = create_supplier(shop, "Oloy bozori", "+998901112233")
    year = timezone.localtime(timezone.now()).year

    purchase = create_purchase(
        shop,
        owner,
        supplier_id=supplier.id,
        items=[_line(sugar, "10", "900.00"), _line(salt, "3", "500.50")],
        note="  Ertaga yetkaziladi ",
    )

    assert purchase.number == f"P-{year}-000001"
    assert purchase.supplier_id == supplier.id
    assert purchase.total_amount == Decimal("10501.50")
    assert purchase.paid_amount == Decimal("10501.50")
    assert purchase.outstanding == Decimal("0.00")
    assert purchase.cost_updated is False
    assert purchase.note == "Ertaga yetkaziladi"

    assert StockMovement.objects.filter(shop=shop).count() == 2
    sugar_movement = StockMovement.objects.get(shop=shop, product=sugar)
    assert sugar_movement.movement_type == "purchase"
    assert sugar_movement.quantity_delta == Decimal("10.000")
    assert sugar_movement.reference_type == "purchase"
    assert sugar_movement.reference_id == purchase.id
    assert sugar_movement.unit_cost == Decimal("900.00")
    assert sugar_movement.created_by_id == owner.id

    balances = {b.product_id: b.quantity for b in StockBalance.objects.filter(shop=shop)}
    assert balances == {sugar.id: Decimal("10.000"), salt.id: Decimal("3.000")}
    assert list_stock(shop).count() == 2

    fetched = get_purchase(shop, purchase.id)
    assert fetched.items.count() == 2
    assert [p.number for p in list_purchases(shop)] == [purchase.number]


def test_variant_purchase_keeps_composition_stock_separate_and_locks_template() -> None:
    owner, shop = _tenant("Baraka")
    shoe = _product(shop, owner, "Krossovka", pack_size=6)
    variant = create_variant(shop, shoe.id, color="Qora")
    template = create_pack_template(
        shop,
        variant.id,
        name="Standart",
        composition=[{"size": 36, "pairs": 2}, {"size": 37, "pairs": 3}],
    )

    purchase = create_purchase(
        shop,
        owner,
        items=[
            {
                "product_id": shoe.id,
                "variant_id": variant.id,
                "pack_template_id": template.id,
                "quantity": Decimal("4"),
                "unit_cost": Decimal("8000.00"),
            }
        ],
    )

    item = PurchaseItem.objects.get(purchase=purchase)
    assert item.variant_id == variant.id
    assert item.pack_template_id == template.id
    assert item.pack_size == 5
    assert item.composition_snapshot == [{"size": 36, "pairs": 2}, {"size": 37, "pairs": 3}]

    balance = StockBalance.objects.get(
        shop=shop,
        product=shoe,
        variant=variant,
        pack_template=template,
    )
    assert balance.quantity == Decimal("4.000")
    assert StockBalance.objects.get(
        shop=shop,
        product=shoe,
        variant__isnull=True,
        pack_template__isnull=True,
    ).quantity == Decimal("0.000")

    movement = StockMovement.objects.get(reference_id=purchase.id)
    assert movement.variant_id == variant.id
    assert movement.pack_template_id == template.id
    assert movement.composition_snapshot == item.composition_snapshot
    assert template.__class__.objects.get(pk=template.pk).is_locked is True

    with pytest.raises(Conflict):
        update_pack_template(
            shop,
            template.id,
            name="O'zgartirildi",
            composition=[{"size": 38, "pairs": 5}],
        )


def test_purchase_tracks_partial_supplier_payments_and_product_snapshots() -> None:
    owner, shop = _tenant("Baraka")
    sugar = _product(shop, owner, "Shakar", pack_size=6)
    supplier = create_supplier(shop, "Oloy bozori")
    purchase = create_purchase(
        shop,
        owner,
        supplier_id=supplier.id,
        items=[_line(sugar, "2", "9000.00")],
        paid_amount=Decimal("5000.00"),
        payment_method="transfer",
    )

    assert purchase.total_amount == Decimal("18000.00")
    assert purchase.paid_amount == Decimal("5000.00")
    assert purchase.outstanding == Decimal("13000.00")
    item = PurchaseItem.objects.get(purchase=purchase)
    assert item.product_name == "Shakar"
    assert item.pack_size == 6
    payment = PurchasePayment.objects.get(purchase=purchase)
    assert payment.amount == Decimal("5000.00")
    assert payment.method == "transfer"
    assert payment.operation_id is not None

    # History keeps the pack contents and name that were saved at purchase time.
    Product.objects.filter(pk=sugar.pk).update(name="Yangi shakar", pack_size=10)
    fetched = get_purchase(shop, purchase.id)
    fetched_item = fetched.items.get()
    assert fetched_item.product_name == "Shakar"
    assert fetched_item.pack_size == 6

    operation_id = uuid4()
    updated, dedupe = record_purchase_payment(
        shop,
        owner,
        purchase.id,
        operation_id=operation_id,
        method="cash",
        amount=Decimal("8000.00"),
    )
    assert dedupe is False
    assert updated.paid_amount == Decimal("13000.00")
    assert updated.outstanding == Decimal("5000.00")

    duplicate, dedupe = record_purchase_payment(
        shop,
        owner,
        purchase.id,
        operation_id=operation_id,
        method="cash",
        amount=Decimal("8000.00"),
    )
    assert dedupe is True
    assert duplicate.paid_amount == Decimal("13000.00")
    assert PurchasePayment.objects.filter(purchase=purchase).count() == 2

    with pytest.raises(OverpaymentRejected):
        record_purchase_payment(
            shop,
            owner,
            purchase.id,
            operation_id=uuid4(),
            method="cash",
            amount=Decimal("5000.01"),
        )
    assert PurchasePayment.objects.filter(purchase=purchase).count() == 2


def test_purchase_rejects_credit_without_supplier_and_initial_overpayment() -> None:
    owner, shop = _tenant("Baraka")
    sugar = _product(shop, owner, "Shakar")
    supplier = create_supplier(shop, "Oloy bozori")

    with pytest.raises(ValidationError):
        create_purchase(
            shop,
            owner,
            items=[_line(sugar, "1", "9000.00")],
            paid_amount=Decimal("5000.00"),
        )
    with pytest.raises(OverpaymentRejected):
        create_purchase(
            shop,
            owner,
            supplier_id=supplier.id,
            items=[_line(sugar, "1", "9000.00")],
            paid_amount=Decimal("9000.01"),
        )
    assert Purchase.objects.filter(shop=shop).count() == 0
    assert PurchasePayment.objects.filter(shop=shop).count() == 0
    assert StockMovement.objects.filter(shop=shop).count() == 0


def test_purchase_payments_migration_backfills_legacy_purchases() -> None:
    import importlib

    from django.apps import apps as django_apps

    owner, shop = _tenant("Baraka")
    sugar = _product(shop, owner, "Shakar", pack_size=6)
    purchase = create_purchase(shop, owner, items=[_line(sugar, "2", "9000.00")])
    Purchase.objects.filter(pk=purchase.pk).update(paid_amount=Decimal("0.00"))
    PurchaseItem.objects.filter(purchase=purchase).update(product_name="", pack_size=1)

    migration: Any = importlib.import_module("inventory.migrations.0003_purchase_payments")
    migration.backfill_existing_purchases(django_apps, None)

    purchase.refresh_from_db()
    item = PurchaseItem.objects.get(purchase=purchase)
    assert purchase.paid_amount == purchase.total_amount
    assert purchase.outstanding == Decimal("0.00")
    assert item.product_name == "Shakar"
    assert item.pack_size == 6


def test_purchase_numbering_is_sequential_and_per_shop() -> None:
    owner_a, shop_a = _tenant("Shop A")
    owner_b, shop_b = _tenant("Shop B")
    product_a = _product(shop_a, owner_a, "A")
    product_b = _product(shop_b, owner_b, "B")
    year = timezone.localtime(timezone.now()).year

    first = create_purchase(shop_a, owner_a, items=[_line(product_a, "1", "100")])
    second = create_purchase(shop_a, owner_a, items=[_line(product_a, "1", "100")])
    other = create_purchase(shop_b, owner_b, items=[_line(product_b, "1", "100")])

    assert first.number == f"P-{year}-000001"
    assert second.number == f"P-{year}-000002"
    assert other.number == f"P-{year}-000001"


def test_purchase_updates_cost_only_on_explicit_confirmation() -> None:
    owner, shop = _tenant("Baraka")
    sugar = _product(shop, owner, "Shakar", cost_price=Decimal("1000.00"))

    create_purchase(shop, owner, items=[_line(sugar, "5", "1200.00")])
    sugar.refresh_from_db()
    assert sugar.cost_price == Decimal("1000.00")

    confirmed = create_purchase(
        shop,
        owner,
        items=[_line(sugar, "2", "1300.00")],
        update_cost=True,
    )
    sugar.refresh_from_db()
    assert sugar.cost_price == Decimal("1300.00")
    assert confirmed.cost_updated is True

    audit = AuditLog.objects.filter(
        shop=shop,
        action="product.price_changed",
        entity_id=sugar.id,
    )
    assert audit.count() == 1
    entry = audit.get()
    assert entry.before == {"cost_price": "1000.00"}
    assert entry.after == {"cost_price": "1300.00"}


def test_purchase_rolls_back_entirely_on_invalid_line() -> None:
    owner, shop = _tenant("Baraka")
    sugar = _product(shop, owner, "Shakar")
    other_owner, other_shop = _tenant("Boshqa")
    foreign = _product(other_shop, other_owner, "Foreign")

    with pytest.raises(NotFound):
        create_purchase(
            shop,
            owner,
            items=[_line(sugar, "5", "900.00"), _line(foreign, "1", "100.00")],
            update_cost=True,
        )

    assert Purchase.objects.filter(shop=shop).count() == 0
    assert StockMovement.objects.filter(shop=shop).count() == 0
    assert not StockBalance.objects.filter(shop=shop, quantity__gt=0).exists()
    sugar.refresh_from_db()
    assert sugar.cost_price == Decimal("1000.00")


def test_purchase_validates_items_supplier_and_tenant() -> None:
    owner, shop = _tenant("Baraka")
    sugar = _product(shop, owner, "Shakar")
    _, other_shop = _tenant("Boshqa")
    foreign_supplier = create_supplier(other_shop, "Foreign")

    with pytest.raises(ValidationError):
        create_purchase(shop, owner, items=[])

    with pytest.raises(ValidationError):
        create_purchase(shop, owner, items=[_line(sugar, "0", "900.00")])

    with pytest.raises(ValidationError):
        create_purchase(shop, owner, items=[_line(sugar, "-2", "900.00")])

    with pytest.raises(ValidationError):
        create_purchase(shop, owner, items=[_line(sugar, "2", "-1.00")])

    with pytest.raises(NotFound):
        create_purchase(
            shop,
            owner,
            items=[_line(sugar, "1", "900.00")],
            supplier_id=foreign_supplier.id,
        )
    assert Purchase.objects.filter(shop=shop).count() == 0


def test_duplicate_product_lines_are_each_recorded_and_locked() -> None:
    owner, shop = _tenant("Baraka")
    sugar = _product(shop, owner, "Shakar")

    create_purchase(
        shop,
        owner,
        items=[_line(sugar, "4", "900.00"), _line(sugar, "6", "950.00")],
    )

    movements = StockMovement.objects.filter(shop=shop, product=sugar)
    assert movements.count() == 2
    assert sum(m.quantity_delta for m in movements) == Decimal("10.000")
    assert StockBalance.objects.get(shop=shop, product=sugar).quantity == Decimal("10.000")


def test_adjustments_write_movement_and_enforce_balance_floor() -> None:
    owner, shop = _tenant("Baraka")
    sugar = _product(shop, owner, "Shakar")
    create_purchase(shop, owner, items=[_line(sugar, "10", "900.00")])

    damaged = create_adjustment(
        shop,
        owner,
        product_id=sugar.id,
        quantity_delta=Decimal("-2.000"),
        reason_code="damage",
        note="Yorilib qolgan",
    )
    assert damaged.movement_type == "adjustment"
    assert damaged.reason_code == "damage"
    assert damaged.quantity_delta == Decimal("-2.000")
    assert StockBalance.objects.get(shop=shop, product=sugar).quantity == Decimal("8.000")

    found = create_adjustment(
        shop,
        owner,
        product_id=sugar.id,
        quantity_delta=Decimal("2"),
        reason_code="found",
    )
    assert found.reason_code == "found"
    assert StockBalance.objects.get(shop=shop, product=sugar).quantity == Decimal("10.000")

    movements_before = StockMovement.objects.filter(shop=shop).count()
    with pytest.raises(InsufficientStock):
        create_adjustment(
            shop,
            owner,
            product_id=sugar.id,
            quantity_delta=Decimal("-100"),
            reason_code="loss",
        )
    assert StockMovement.objects.filter(shop=shop).count() == movements_before
    assert StockBalance.objects.get(shop=shop, product=sugar).quantity == Decimal("10.000")


def test_adjustment_validation() -> None:
    owner, shop = _tenant("Baraka")
    sugar = _product(shop, owner, "Shakar")
    other_owner, other_shop = _tenant("Boshqa")
    foreign = _product(other_shop, other_owner, "Foreign")

    with pytest.raises(ValidationError):
        create_adjustment(
            shop,
            owner,
            product_id=sugar.id,
            quantity_delta=Decimal("0"),
            reason_code="other",
        )

    with pytest.raises(ValidationError):
        create_adjustment(
            shop,
            owner,
            product_id=sugar.id,
            quantity_delta=Decimal("1"),
            reason_code="",
        )

    with pytest.raises(ValidationError):
        create_adjustment(
            shop,
            owner,
            product_id=sugar.id,
            quantity_delta=Decimal("1"),
            reason_code="made_up",
        )

    with pytest.raises(NotFound):
        create_adjustment(
            shop,
            owner,
            product_id=foreign.id,
            quantity_delta=Decimal("1"),
            reason_code="found",
        )
    assert StockMovement.objects.filter(shop=shop).count() == 0


def test_purchase_and_adjustment_require_whole_packs() -> None:
    owner, shop = _tenant("Baraka")
    sugar = _product(shop, owner, "Shakar")

    for invalid in ("0.001", "0.1", "1.5", "2.333", "0", "-1"):
        with pytest.raises(InvalidQuantity) as exc_info:
            create_purchase(shop, owner, items=[_line(sugar, invalid, "900.00")])
        assert exc_info.value.code == "invalid_quantity"
        assert exc_info.value.details == {"field": "quantity"}
    assert Purchase.objects.filter(shop=shop).count() == 0
    assert StockMovement.objects.filter(shop=shop).count() == 0

    create_purchase(shop, owner, items=[_line(sugar, "5", "900.00")])
    for invalid in ("0.5", "1.500", "-2.250", "0", "abc"):
        invalid_delta: Any = Decimal(invalid) if invalid != "abc" else invalid
        with pytest.raises(InvalidQuantity) as exc_info:
            create_adjustment(
                shop,
                owner,
                product_id=sugar.id,
                quantity_delta=invalid_delta,
                reason_code="found",
            )
        assert exc_info.value.code == "invalid_quantity"
        assert exc_info.value.details == {"field": "quantity_delta"}
    assert StockBalance.objects.get(shop=shop, product=sugar).quantity == Decimal("5.000")
    assert StockMovement.objects.filter(shop=shop).count() == 1

    adjusted = create_adjustment(
        shop,
        owner,
        product_id=sugar.id,
        quantity_delta=Decimal("-2"),
        reason_code="damage",
    )
    assert adjusted.quantity_delta == Decimal("-2.000")
    assert StockBalance.objects.get(shop=shop, product=sugar).quantity == Decimal("3.000")


def test_ledger_is_append_only() -> None:
    owner, shop = _tenant("Baraka")
    sugar = _product(shop, owner, "Shakar")
    create_purchase(shop, owner, items=[_line(sugar, "5", "900.00")])
    movement = StockMovement.objects.get(shop=shop)

    movement.quantity_delta = Decimal("99.000")
    with pytest.raises(AppendOnlyError):
        movement.save()

    with pytest.raises(AppendOnlyError):
        movement.delete()

    assert StockMovement.objects.get(pk=movement.pk).quantity_delta == Decimal("5.000")


def test_balance_equals_sum_of_movements_on_seeded_dataset() -> None:
    """M3 exit criterion: ledger reconciliation for every product in a seeded shop."""
    owner, shop = _tenant("Baraka")
    products = [_product(shop, owner, f"P{i}", min_stock=Decimal("2.000")) for i in range(4)]
    # Another tenant's data must never leak into the reconciliation.
    other_owner, other_shop = _tenant("Boshqa")
    other_product = _product(other_shop, other_owner, "Foreign")
    create_purchase(other_shop, other_owner, items=[_line(other_product, "100", "10.00")])

    create_purchase(
        shop,
        owner,
        items=[
            _line(products[0], "10", "100.00"),
            _line(products[1], "20", "200.00"),
            _line(products[2], "5", "300.00"),
        ],
        update_cost=True,
    )
    create_purchase(shop, owner, items=[_line(products[0], "7", "110.00")])
    create_adjustment(
        shop,
        owner,
        product_id=products[0].id,
        quantity_delta=Decimal("-2"),
        reason_code="damage",
    )
    create_adjustment(
        shop,
        owner,
        product_id=products[1].id,
        quantity_delta=Decimal("1"),
        reason_code="recount",
    )
    create_adjustment(
        shop,
        owner,
        product_id=products[3].id,
        quantity_delta=Decimal("3"),
        reason_code="found",
    )

    balances = {b.product_id: b.quantity for b in StockBalance.objects.filter(shop=shop)}
    for product in products:
        movements = StockMovement.objects.filter(shop=shop, product=product)
        assert movements.exists()
        assert balances[product.id] == sum((m.quantity_delta for m in movements), Decimal("0"))

    assert balances[products[0].id] == Decimal("15.000")
    assert balances[products[1].id] == Decimal("21.000")
    assert balances[products[2].id] == Decimal("5.000")
    assert balances[products[3].id] == Decimal("3.000")

    # Every purchase line produced exactly one purchase movement and vice versa.
    purchase_lines = sum(p.items.count() for p in Purchase.objects.filter(shop=shop))
    assert (
        StockMovement.objects.filter(shop=shop, movement_type="purchase").count() == purchase_lines
    )
    assert StockMovement.objects.filter(shop=shop, movement_type="adjustment").count() == 3


def test_low_stock_list_respects_min_stock_and_archive() -> None:
    owner, shop = _tenant("Baraka")
    tracked = _product(shop, owner, "Shakar", min_stock=Decimal("5.000"))
    tracked_archived = _product(
        shop,
        owner,
        "Archived",
        min_stock=Decimal("5.000"),
        barcode="BC-ARCH",
        sku="SKU-ARCH",
    )
    archive_product(shop, owner, tracked_archived.id)
    untracked = _product(
        shop,
        owner,
        "Untracked",
        min_stock=Decimal("0.000"),
        barcode="BC-UNTRACKED",
        sku="SKU-UNTRACKED",
    )

    # Zero on hand <= min_stock means it is already low.
    assert [p.id for p in low_stock(shop)] == [tracked.id]

    create_purchase(
        shop,
        owner,
        items=[
            _line(tracked, "10", "900.00"),
            _line(untracked, "1", "100.00"),
        ],
    )
    assert list(low_stock(shop)) == []

    create_adjustment(
        shop,
        owner,
        product_id=tracked.id,
        quantity_delta=Decimal("-7.000"),
        reason_code="loss",
    )
    assert [p.id for p in low_stock(shop)] == [tracked.id]
    low_row: Any = low_stock(shop).get()
    assert low_row.stock_quantity == Decimal("3.000")


def test_movement_filters_and_tenant_scope() -> None:
    owner, shop = _tenant("Baraka")
    sugar = _product(shop, owner, "Shakar")
    other_product = _product(
        shop,
        owner,
        "Tuz",
        barcode="BC-TUZ",
        sku="SKU-TUZ",
        min_stock=Decimal("0.000"),
    )
    other_owner, other_shop = _tenant("Boshqa")
    foreign = _product(other_shop, other_owner, "Foreign")

    purchase = create_purchase(shop, owner, items=[_line(sugar, "5", "900.00")])
    create_adjustment(
        shop,
        owner,
        product_id=other_product.id,
        quantity_delta=Decimal("2.000"),
        reason_code="found",
    )

    assert list_movements(shop).count() == 2
    assert [m.id for m in list_movements(shop, product_id=str(sugar.id))] == [
        StockMovement.objects.get(shop=shop, product=sugar).id
    ]
    assert list_movements(shop, movement_type="adjustment").count() == 1
    assert list_movements(shop, movement_type="purchase").count() == 1
    today = timezone.localdate().isoformat()
    assert list_movements(shop, date_from=today, date_to=today).count() == 2

    with pytest.raises(ValidationError):
        list_movements(shop, movement_type="bogus")
    with pytest.raises(ValidationError):
        list_movements(shop, date_from="16-12-2026")
    with pytest.raises(NotFound):
        list_movements(shop, product_id=str(foreign.id))

    # Another tenant cannot fetch this purchase.
    with pytest.raises(NotFound):
        get_purchase(other_shop, purchase.id)
    assert list_purchases(other_shop).count() == 0
