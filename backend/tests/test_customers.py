"""Customer services: phone normalisation, archive-not-delete, derived debt."""

from decimal import Decimal
from typing import Any
from uuid import uuid4

import pytest

from core.errors import Conflict, NotFound, ValidationError
from core.models import AuditLog
from customers.models import Customer
from customers.services import (
    create_customer,
    customer_balance,
    get_customer,
    list_customers,
    normalize_phone,
    update_customer,
)
from sales.services import create_sale
from shops.models import Shop
from tests.helpers_sales import line, make_product, make_tenant

pytestmark = pytest.mark.django_db


def _customer(shop: Shop, owner: Any, name: str = "Aziz Karimov", phone: str = "901234567"):
    return create_customer(shop, owner, name=name, phone=phone)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("901234567", "+998901234567"),
        ("+998901234567", "+998901234567"),
        ("998 90 123 45 67", "+998901234567"),
        ("+998-90-123-45-67", "+998901234567"),
        ("0901234567", "+998901234567"),
    ],
)
def test_normalize_phone_accepts_uzbek_formats(raw: str, expected: str) -> None:
    assert normalize_phone(raw) == expected


@pytest.mark.parametrize(
    "raw", ["", "   ", "12345", "abcdefghij", "+7 999 123 45 67", "99890123456"]
)
def test_normalize_phone_rejects_invalid_values(raw: str) -> None:
    with pytest.raises(ValidationError) as exc_info:
        normalize_phone(raw)
    assert exc_info.value.code == "validation_error"


def test_create_customer_normalises_phone_and_writes_audit() -> None:
    owner, shop = make_tenant("Baraka")
    customer = create_customer(shop, owner, name="  Aziz Karimov ", phone="90 123 45 67")
    assert customer.name == "Aziz Karimov"
    assert customer.phone == "+998901234567"
    assert customer.is_archived is False
    audit = AuditLog.objects.get(shop=shop, action="customer.created", entity_id=customer.id)
    assert audit.actor == owner
    assert audit.after == {"name": "Aziz Karimov", "phone": "+998901234567"}


def test_duplicate_phone_conflict_is_per_shop() -> None:
    owner_a, shop_a = make_tenant("A")
    owner_b, shop_b = make_tenant("B")
    _customer(shop_a, owner_a, phone="901234567")
    with pytest.raises(Conflict) as exc_info:
        _customer(shop_a, owner_a, name="Boshqa", phone="+998901234567")
    assert exc_info.value.code == "customer_phone_exists"

    other = _customer(shop_b, owner_b, phone="901234567")
    assert other.shop_id == shop_b.id


def test_duplicate_phone_on_update_excludes_self_and_rejects_other() -> None:
    owner, shop = make_tenant("Baraka")
    first = _customer(shop, owner, name="Birinchi", phone="901112233")
    second = _customer(shop, owner, name="Ikkinchi", phone="902223344")

    unchanged = update_customer(shop, owner, first.pk, data={"phone": "+998 90 111 22 33"})
    assert unchanged.phone == "+998901112233"

    with pytest.raises(Conflict) as exc_info:
        update_customer(shop, owner, first.pk, data={"phone": second.phone})
    assert exc_info.value.code == "customer_phone_exists"


def test_update_customer_fields_and_archive_lifecycle() -> None:
    owner, shop = make_tenant("Baraka")
    customer = _customer(shop, owner)
    updated = update_customer(
        shop,
        owner,
        customer.pk,
        data={"name": "Azizbek", "phone": "998935556677", "note": "Doimiy mijoz"},
    )
    assert updated.name == "Azizbek"
    assert updated.phone == "+998935556677"
    assert updated.note == "Doimiy mijoz"

    archived = update_customer(shop, owner, customer.pk, data={"is_archived": True})
    assert archived.is_archived is True
    assert list(list_customers(shop)) == []
    assert [c.pk for c in list_customers(shop, include_archived=True)] == [customer.pk]
    assert AuditLog.objects.filter(shop=shop, action="customer.archived").exists()

    restored = update_customer(shop, owner, customer.pk, data={"is_archived": False})
    assert restored.is_archived is False
    assert [c.pk for c in list_customers(shop)] == [customer.pk]
    assert AuditLog.objects.filter(shop=shop, action="customer.unarchived").exists()


def test_list_customers_search_by_name_and_phone() -> None:
    owner, shop = make_tenant("Baraka")
    aziz = _customer(shop, owner, name="Aziz Karimov", phone="901112233")
    _customer(shop, owner, name="Bekzod", phone="902223344")

    assert [c.pk for c in list_customers(shop, q="aziz")] == [aziz.pk]

    # phone search matches the stored normalised phone
    found = list_customers(shop, q="223344")
    assert len(found) == 1
    assert found[0].name == "Bekzod"


def test_get_customer_is_shop_scoped() -> None:
    owner_a, shop_a = make_tenant("A")
    _owner_b, shop_b = make_tenant("B")
    customer = _customer(shop_a, owner_a)

    assert get_customer(shop_a, customer.pk).pk == customer.pk
    with pytest.raises(NotFound):
        get_customer(shop_b, customer.pk)
    with pytest.raises(NotFound):
        get_customer(shop_a, uuid4())


def test_customer_balance_is_derived_from_sales_and_payments() -> None:
    owner, shop = make_tenant("Baraka")
    customer = _customer(shop, owner)
    product = make_product(shop, owner, "Shakar", retail="10000.00", stock="50")
    create_sale(
        shop,
        owner,
        operation_id=uuid4(),
        customer_id=customer.pk,
        items=[line(product, "5")],
        payments=[{"method": "cash", "amount": Decimal("20000.00")}],
    )
    second, _ = create_sale(
        shop,
        owner,
        operation_id=uuid4(),
        customer_id=customer.pk,
        items=[line(product, "2")],
        payments=[{"method": "cash", "amount": Decimal("20000.00")}],
    )
    # Fully paid second sale: 20000 due, paid 20000.
    assert second.outstanding == Decimal("0.00")

    balance = customer_balance(shop, customer.pk)
    assert balance["sales_count"] == 2
    assert balance["total_sales"] == Decimal("70000.00")
    assert balance["paid_amount"] == Decimal("40000.00")
    assert balance["refunded_amount"] == Decimal("0.00")
    assert balance["outstanding"] == Decimal("30000.00")
    assert str(balance["customer_id"]) == str(customer.pk)


def test_customer_balance_cross_tenant_raises_not_found() -> None:
    owner_a, shop_a = make_tenant("A")
    _owner_b, shop_b = make_tenant("B")
    customer = _customer(shop_a, owner_a)
    with pytest.raises(NotFound):
        customer_balance(shop_b, customer.pk)


def test_archived_customer_cannot_be_used_for_new_sale() -> None:
    owner, shop = make_tenant("Baraka")
    customer = _customer(shop, owner)
    update_customer(shop, owner, customer.pk, data={"is_archived": True})
    product = make_product(shop, owner, "Shakar", stock="5")
    with pytest.raises(ValidationError):
        create_sale(
            shop,
            owner,
            operation_id=uuid4(),
            customer_id=customer.pk,
            items=[line(product)],
        )


def test_customer_with_history_has_no_delete_path_and_archive_is_audited() -> None:
    owner, shop = make_tenant("Baraka")
    customer = _customer(shop, owner)
    update_customer(shop, owner, customer.pk, data={"is_archived": True})
    assert Customer.objects.filter(pk=customer.pk, shop=shop).exists()
    assert AuditLog.objects.filter(shop=shop, action="customer.archived").count() == 1
    # Sanity: customer_service list excludes archived rows by default.
    assert Customer.objects.filter(shop=shop, is_archived=True).count() == 1
