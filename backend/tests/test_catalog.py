"""Catalog models + services: categories, suppliers, products, tiers."""

import time
from decimal import Decimal
from typing import Any

import pytest
from django.db import IntegrityError, transaction

from accounts.models import Role, User
from catalog.models import Product
from catalog.services import (
    add_price_tier,
    archive_product,
    create_category,
    create_product,
    create_supplier,
    delete_category,
    get_product,
    list_categories,
    list_products,
    list_suppliers,
    remove_price_tier,
    rename_category,
    unarchive_product,
    update_product,
    update_supplier,
)
from core.errors import Conflict, InvalidQuantity, NotFound, ValidationError
from inventory.models import StockBalance, StockMovement
from shops.models import Shop
from shops.services.create_shop import create_shop_with_owner
from tests.factories import make_user

pytestmark = pytest.mark.django_db


def _tenant(name: str = "Baraka Savdo") -> tuple[User, Shop]:
    owner = make_user()
    shop = create_shop_with_owner(owner=owner, name=name)
    return owner, shop


def _product(shop: Shop, owner: User, **overrides: Any) -> Product:
    values: dict[str, Any] = {
        "name": "Shakar 1kg",
        "sku": "SH-001",
        "barcode": "4780000000011",
        "cost_price": Decimal("9000.00"),
        "retail_price": Decimal("12000.00"),
        "wholesale_price": Decimal("11000.00"),
        "min_stock": Decimal("5.000"),
    }
    values.update(overrides)
    return create_product(shop, owner, **values)


def test_onboarding_makes_owner_membership() -> None:
    owner, shop = _tenant()

    membership = shop.memberships.get()
    assert membership.user_id == owner.id
    assert membership.role == Role.OWNER
    assert list(list_products(shop)) == []


def test_categories_crud_and_case_insensitive_uniqueness() -> None:
    _, shop = _tenant()

    category = create_category(shop, "  Oziq-ovqat  ")
    assert category.name == "Oziq-ovqat"
    assert [c.name for c in list_categories(shop)] == ["Oziq-ovqat"]

    with pytest.raises(Conflict) as exc_info:
        create_category(shop, "oziq-OVQAT")
    assert exc_info.value.code == "category_already_exists"

    renamed = rename_category(shop, category.id, "Ichimliklar")
    assert renamed.name == "Ichimliklar"

    other = create_category(shop, "Boshqa")
    with pytest.raises(Conflict):
        rename_category(shop, other.id, "ichimliklar")

    delete_category(shop, other.id)
    assert [c.name for c in list_categories(shop)] == ["Ichimliklar"]


def test_category_name_is_validated() -> None:
    _, shop = _tenant()
    with pytest.raises(ValidationError):
        create_category(shop, "   ")


def test_category_with_products_cannot_be_deleted() -> None:
    owner, shop = _tenant()
    category = create_category(shop, "Oziq-ovqat")
    _product(shop, owner, category_id=category.id)

    with pytest.raises(Conflict) as exc_info:
        delete_category(shop, category.id)
    assert exc_info.value.code == "category_in_use"


def test_suppliers_crud_and_uniqueness() -> None:
    _, shop = _tenant()

    supplier = create_supplier(shop, "  Oloy bozori ", " +998901112233 ")
    assert supplier.name == "Oloy bozori"
    assert supplier.phone == "+998901112233"

    with pytest.raises(Conflict) as exc_info:
        create_supplier(shop, "oloy BOZORI")
    assert exc_info.value.code == "supplier_already_exists"

    updated = update_supplier(shop, supplier.id, name="Chorsu", phone="123")
    assert (updated.name, updated.phone) == ("Chorsu", "123")

    other = create_supplier(shop, "Boshqa")
    with pytest.raises(Conflict):
        update_supplier(shop, other.id, name="CHORSU")

    assert [s.name for s in list_suppliers(shop)] == ["Boshqa", "Chorsu"]


def test_product_create_and_update_writes_audit_on_price_change() -> None:
    owner, shop = _tenant()
    category = create_category(shop, "Oziq-ovqat")

    product = _product(shop, owner, category_id=category.id)

    assert product.category_id == category.id
    assert not hasattr(product, "unit_id")
    assert product.cost_price == Decimal("9000.00")
    assert product.retail_price == Decimal("12000.00")

    updated = update_product(shop, owner, product.id, data={"retail_price": Decimal("13500.00")})
    assert updated.retail_price == Decimal("13500.00")

    audit = product.shop.audit_logs.filter(entity="product", entity_id=product.id)
    assert audit.filter(action="product.price_changed").count() == 1
    entry = audit.get(action="product.price_changed")
    assert entry.before == {"retail_price": "12000.00"}
    assert entry.after == {"retail_price": "13500.00"}


def test_product_create_with_initial_stock_records_single_movement() -> None:
    owner, shop = _tenant()
    product = create_product(
        shop,
        owner,
        name="Boshlang'ich qoldiq",
        cost_price=Decimal("8500.00"),
        initial_quantity="12",
    )

    balance = StockBalance.objects.get(shop=shop, product=product)
    assert balance.quantity == Decimal("12.000")
    movement = StockMovement.objects.get(shop=shop, product=product)
    assert movement.movement_type == StockMovement.MovementType.INITIAL
    assert movement.quantity_delta == Decimal("12.000")
    assert movement.reference_type == "product"
    assert movement.reference_id == product.id
    assert movement.unit_cost == Decimal("8500.00")
    assert movement.created_by_id == owner.id

    created_audit = product.shop.audit_logs.get(action="product.created", entity_id=product.id)
    assert created_audit.after is not None
    assert created_audit.after["initial_quantity"] == "12.000"

    zero_product = create_product(shop, owner, name="Nol qoldiq")
    assert StockBalance.objects.get(shop=shop, product=zero_product).quantity == Decimal("0.000")
    assert not StockMovement.objects.filter(shop=shop, product=zero_product).exists()


@pytest.mark.parametrize("invalid", ["-1", "1.5", "abc", None, True])
def test_product_create_rejects_invalid_initial_stock(invalid: Any) -> None:
    owner, shop = _tenant()

    with pytest.raises(InvalidQuantity) as exc_info:
        create_product(shop, owner, name="Yaroqsiz qoldiq", initial_quantity=invalid)

    assert exc_info.value.code == "invalid_quantity"
    assert exc_info.value.details == {"field": "initial_quantity"}
    assert Product.objects.filter(shop=shop).count() == 0
    assert StockBalance.objects.filter(shop=shop).count() == 0
    assert StockMovement.objects.filter(shop=shop).count() == 0


def test_product_validates_money_and_quantity() -> None:
    owner, shop = _tenant()

    with pytest.raises(ValidationError):
        _product(shop, owner, retail_price=Decimal("-1.00"))

    with pytest.raises(ValidationError):
        _product(shop, owner, min_stock=Decimal("-1.000"))

    with pytest.raises(ValidationError):
        _product(shop, owner, name="   ")


def test_product_rejects_foreign_category() -> None:
    owner, shop = _tenant("Shop A")
    _, other_shop = _tenant("Shop B")

    foreign_category = create_category(other_shop, "Foreign")
    with pytest.raises(NotFound):
        create_product(
            shop,
            owner,
            name="X",
            category_id=foreign_category.id,
        )


def test_barcode_and_sku_unique_per_shop_and_blank_is_reusable() -> None:
    owner, shop = _tenant("Shop A")
    other_owner, other_shop = _tenant("Shop B")

    product = _product(shop, owner)

    with pytest.raises(Conflict) as exc_info:
        _product(shop, owner, name="Boshqa", sku="SH-002")
    assert exc_info.value.code == "barcode_already_exists"

    with pytest.raises(Conflict) as exc_info:
        _product(shop, owner, name="Boshqa", barcode="4780000000028")
    assert exc_info.value.code == "sku_already_exists"

    # Blank barcodes / SKUs are not considered duplicates.
    blank_a = _product(shop, owner, name="A", sku="", barcode="")
    blank_b = _product(shop, owner, name="B", sku=None, barcode=None)
    assert blank_a.barcode == "" and blank_b.barcode == ""

    # The same code is allowed in another tenant.
    foreign = _product(other_shop, other_owner)
    assert foreign.barcode == product.barcode
    assert foreign.sku == product.sku

    # DB-level safety net: bypassing the service still fails on duplicates.
    with pytest.raises(IntegrityError), transaction.atomic():
        Product.objects.create(
            shop=shop,
            name="Direct",
            barcode=product.barcode,
        )


def test_update_product_rejects_foreign_barcode() -> None:
    owner, shop = _tenant()
    _product(shop, owner)
    second = _product(shop, owner, name="Tuz", sku="SH-002", barcode="4780000000028")

    with pytest.raises(Conflict) as exc_info:
        update_product(shop, owner, second.id, data={"barcode": "4780000000011"})
    assert exc_info.value.code == "barcode_already_exists"


def test_archive_hides_product_and_unarchive_restores_it() -> None:
    owner, shop = _tenant()
    product = _product(shop, owner)

    archived = archive_product(shop, owner, product.id)
    assert archived.is_archived is True
    assert list(list_products(shop)) == []
    assert [p.id for p in list_products(shop, include_archived=True)] == [product.id]

    restored = unarchive_product(shop, owner, product.id)
    assert restored.is_archived is False
    assert [p.id for p in list_products(shop)] == [product.id]


def test_price_tiers_add_remove_and_uniqueness() -> None:
    owner, shop = _tenant()
    product = _product(shop, owner)

    tier = add_price_tier(shop, product.id, min_quantity=10, price=Decimal("10500.00"))
    assert tier.price == Decimal("10500.00")

    with pytest.raises(Conflict) as exc_info:
        add_price_tier(shop, product.id, min_quantity=10, price=Decimal("10400.00"))
    assert exc_info.value.code == "tier_already_exists"

    with pytest.raises(ValidationError):
        add_price_tier(shop, product.id, min_quantity=1, price=Decimal("10000.00"))

    with pytest.raises(ValidationError):
        add_price_tier(shop, product.id, min_quantity=20, price=Decimal("-1.00"))

    remove_price_tier(shop, product.id, tier.id)
    assert list(product.price_tiers.all()) == []

    with pytest.raises(NotFound):
        remove_price_tier(shop, product.id, tier.id)


def test_product_search_filters() -> None:
    owner, shop = _tenant()
    food = create_category(shop, "Oziq-ovqat")
    drinks = create_category(shop, "Ichimliklar")

    _product(shop, owner, category_id=food.id)
    _product(
        shop,
        owner,
        name="Coca-Cola 1.5L",
        sku="CC-15",
        barcode="4780000001015",
        category_id=drinks.id,
        min_stock=Decimal("10.000"),
    )
    archived = _product(shop, owner, name="Archived Cola", sku="AR-1", barcode="999")
    archive_product(shop, owner, archived.id)
    uncategorized = _product(
        shop,
        owner,
        name="Non",
        sku="NON-1",
        barcode="4780000002026",
    )

    assert [p.name for p in list_products(shop, q="cola")] == ["Coca-Cola 1.5L"]
    assert [p.name for p in list_products(shop, q="CC-15")] == ["Coca-Cola 1.5L"]
    assert [p.name for p in list_products(shop, barcode="4780000001015")] == ["Coca-Cola 1.5L"]
    assert [p.name for p in list_products(shop, barcode="4780000000011")] == ["Shakar 1kg"]
    assert [p.name for p in list_products(shop, barcode="999")] == []
    assert [p.name for p in list_products(shop, category_id=str(food.id))] == ["Shakar 1kg"]
    assert [p.name for p in list_products(shop, q="cola", category_id=str(food.id))] == []
    assert [p.name for p in list_products(shop, category_id="none")] == [uncategorized.name]
    assert [p.name for p in list_products(shop, q="cola", category_id="none")] == []

    with pytest.raises(ValidationError):
        list_products(shop, category_id="not-a-uuid")


def test_product_pack_size_defaults_is_stored_and_validated() -> None:
    owner, shop = _tenant()
    default_product = _product(shop, owner)
    assert default_product.pack_size == 1

    ten_pack = create_product(
        shop,
        owner,
        name="10 donalik shakar",
        pack_size=10,
    )
    assert ten_pack.pack_size == 10

    updated = update_product(shop, owner, ten_pack.id, data={"pack_size": 12})
    assert updated.pack_size == 12
    assert get_product(shop, ten_pack.id).pack_size == 12

    for invalid in (0, -1, 1.5, "2.5", Decimal("2.500"), "abc", None, True):
        with pytest.raises(InvalidQuantity) as exc_info:
            update_product(shop, owner, ten_pack.id, data={"pack_size": invalid})
        assert exc_info.value.code == "invalid_quantity"
        assert exc_info.value.details == {"field": "pack_size"}
        with pytest.raises(InvalidQuantity):
            create_product(
                shop,
                owner,
                name="Yaroqsiz pachka",
                pack_size=invalid,
            )
    assert Product.objects.filter(shop=shop).count() == 2

    with pytest.raises(IntegrityError), transaction.atomic():
        Product.objects.filter(pk=ten_pack.pk).update(pack_size=0)


def test_get_product_is_shop_scoped() -> None:
    owner, shop = _tenant("Shop A")
    _, other_shop = _tenant("Shop B")
    product = _product(shop, owner)

    assert get_product(shop, product.id).id == product.id
    with pytest.raises(NotFound):
        get_product(other_shop, product.id)


def test_trigram_search_stays_under_100ms_on_5000_products() -> None:
    """M3 exit criterion: search latency on a 5 000-product catalog."""
    from django.db import connection

    _, shop = _tenant("Katta ombor")
    Product.objects.bulk_create(
        [
            Product(
                shop=shop,
                name=f"Mahsulot {i:05d} shakar {i % 17}kg",
                sku=f"SKU-{i:05d}",
                barcode=f"4780000{i:06d}",
            )
            for i in range(5000)
        ],
        batch_size=1000,
    )
    with connection.cursor() as cursor:
        cursor.execute("ANALYZE products")

    # Warm the connection and the index cache.
    assert len(list(list_products(shop, q="shakar 3kg"))) > 0

    timings: list[float] = []
    for _ in range(5):
        started = time.perf_counter()
        rows = list(list_products(shop, q="shakar 3kg"))
        timings.append(time.perf_counter() - started)
    timings.sort()
    median = timings[len(timings) // 2]

    assert len(rows) > 0
    assert median < 0.1, f"median trigram search {median * 1000:.1f} ms exceeds 100 ms"
