"""Customers REST API: CRUD, balance and cross-tenant isolation."""

from decimal import Decimal
from uuid import uuid4

import pytest
from rest_framework.test import APIClient

from accounts.models import User
from customers.services import create_customer
from sales.services import add_payment, create_sale
from tests.helpers_sales import line, make_product, make_tenant

pytestmark = pytest.mark.django_db


def _client(user: User) -> APIClient:
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def test_customer_endpoints_require_authentication() -> None:
    client = APIClient()
    some_id = uuid4()
    for method, path, payload in (
        ("get", "/api/v1/customers", None),
        ("get", "/api/v1/customers/debtors", None),
        ("post", "/api/v1/customers", {"name": "A", "phone": "901234567"}),
        ("get", f"/api/v1/customers/{some_id}", None),
        ("patch", f"/api/v1/customers/{some_id}", {"name": "B"}),
        ("get", f"/api/v1/customers/{some_id}/balance", None),
        ("get", f"/api/v1/customers/{some_id}/sales", None),
        ("get", f"/api/v1/customers/{some_id}/payments", None),
    ):
        response = getattr(client, method)(path, payload, format="json")
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "auth_required"


def test_customer_api_crud_validation_and_archive() -> None:
    owner, _shop = make_tenant("Baraka")
    client = _client(owner)

    response = client.post(
        "/api/v1/customers",
        {"name": "  Aziz Karimov ", "phone": "90 123 45 67", "note": "Doimiy mijoz"},
        format="json",
    )
    assert response.status_code == 201, response.json()
    data = response.json()["data"]
    customer_id = data["id"]
    assert data["name"] == "Aziz Karimov"
    assert data["phone"] == "+998901234567"
    assert data["note"] == "Doimiy mijoz"
    assert data["is_archived"] is False

    duplicate = client.post(
        "/api/v1/customers",
        {"name": "Boshqa", "phone": "+998901234567"},
        format="json",
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "customer_phone_exists"

    invalid = client.post(
        "/api/v1/customers",
        {"name": "Xato", "phone": "123"},
        format="json",
    )
    assert invalid.status_code == 422
    assert invalid.json()["error"]["code"] == "validation_error"

    listing = client.get("/api/v1/customers")
    assert listing.status_code == 200
    body = listing.json()
    assert [row["id"] for row in body["data"]] == [customer_id]
    assert body["page"] == {"next_cursor": None, "has_more": False}
    assert [row["id"] for row in client.get("/api/v1/customers?q=aziz").json()["data"]] == [
        customer_id
    ]

    detail = client.get(f"/api/v1/customers/{customer_id}")
    assert detail.status_code == 200
    assert detail.json()["data"]["phone"] == "+998901234567"

    patched = client.patch(
        f"/api/v1/customers/{customer_id}",
        {"name": "Azizbek", "phone": "998935556677", "note": "Yangi izoh"},
        format="json",
    )
    assert patched.status_code == 200
    assert patched.json()["data"]["name"] == "Azizbek"
    assert patched.json()["data"]["phone"] == "+998935556677"

    archived = client.patch(
        f"/api/v1/customers/{customer_id}",
        {"is_archived": True},
        format="json",
    )
    assert archived.status_code == 200
    assert archived.json()["data"]["is_archived"] is True
    assert client.get("/api/v1/customers").json()["data"] == []
    assert len(client.get("/api/v1/customers?include_archived=true").json()["data"]) == 1


def test_customer_api_balance_history_and_tenant_isolation() -> None:
    owner, shop = make_tenant("Baraka")
    customer = create_customer(shop, owner, name="Aziz Karimov", phone="901234567")
    product = make_product(shop, owner, "Shakar", retail="10000.00", stock="20.000")
    sale, _ = create_sale(
        shop,
        owner,
        operation_id=uuid4(),
        customer_id=customer.pk,
        items=[line(product, "5")],
        payments=[{"method": "cash", "amount": Decimal("20000.00")}],
    )
    client = _client(owner)

    balance = client.get(f"/api/v1/customers/{customer.pk}/balance")
    assert balance.status_code == 200
    data = balance.json()["data"]
    assert data == {
        "customer_id": str(customer.pk),
        "sales_count": 1,
        "total_sales": "50000.00",
        "paid_amount": "20000.00",
        "refunded_amount": "0.00",
        "outstanding": "30000.00",
    }

    sales = client.get(f"/api/v1/customers/{customer.pk}/sales")
    assert sales.status_code == 200
    sales_body = sales.json()
    assert [row["id"] for row in sales_body["data"]] == [str(sale.pk)]
    assert sales_body["data"][0]["outstanding"] == "30000.00"
    assert sales_body["data"][0]["number"] == sale.number
    assert "page" in sales_body

    payments = client.get(f"/api/v1/customers/{customer.pk}/payments")
    assert payments.status_code == 200
    payment_body = payments.json()
    assert len(payment_body["data"]) == 1
    assert payment_body["data"][0]["amount"] == "20000.00"
    assert payment_body["data"][0]["sale_id"] == str(sale.pk)

    owner_b, _shop_b = make_tenant("Boshqa")
    client_b = _client(owner_b)
    for path in (
        f"/api/v1/customers/{customer.pk}",
        f"/api/v1/customers/{customer.pk}/balance",
        f"/api/v1/customers/{customer.pk}/sales",
        f"/api/v1/customers/{customer.pk}/payments",
    ):
        response = client_b.get(path)
        assert response.status_code == 404, path
        assert response.json()["error"]["code"] == "not_found"

    patch_response = client_b.patch(
        f"/api/v1/customers/{customer.pk}",
        {"name": "O'g'irlash"},
        format="json",
    )
    assert patch_response.status_code == 404
    assert client_b.get("/api/v1/customers").json()["data"] == []


def test_customer_debtors_aggregate_repeat_credit_sales_and_payments() -> None:
    owner, shop = make_tenant("Baraka")
    customer = create_customer(
        shop,
        owner,
        name="Aziz Karimov",
        phone="901234567",
    )
    other = create_customer(shop, owner, name="Bekzod Karimov", phone="901234568")
    product = make_product(
        shop,
        owner,
        name="pachka mahsulot",
        retail="100000.00",
        stock="10.000",
    )
    client = _client(owner)

    first, _ = create_sale(
        shop,
        owner,
        operation_id=uuid4(),
        customer_id=customer.pk,
        items=[line(product, "1")],
        payments=[{"method": "cash", "amount": Decimal("50000.00")}],
    )
    create_sale(
        shop,
        owner,
        operation_id=uuid4(),
        customer_id=customer.pk,
        items=[line(product, "1")],
        payments=[{"method": "cash", "amount": Decimal("50000.00")}],
    )
    # A fully paid sale for another customer must not create a debtor row.
    create_sale(
        shop,
        owner,
        operation_id=uuid4(),
        customer_id=other.pk,
        items=[line(product, "1")],
        payments=[{"method": "cash", "amount": Decimal("100000.00")}],
    )

    response = client.get("/api/v1/customers/debtors")
    assert response.status_code == 200
    assert response.json()["data"] == [
        {
            "customer_id": str(customer.pk),
            "name": "Aziz Karimov",
            "phone": "+998901234567",
            "sales_count": 2,
            "outstanding": "100000.00",
            "is_archived": False,
        }
    ]

    add_payment(
        shop,
        owner,
        first.pk,
        operation_id=uuid4(),
        method="cash",
        amount=Decimal("20000.00"),
    )
    updated = client.get("/api/v1/customers/debtors").json()["data"]
    assert updated[0]["outstanding"] == "80000.00"
    balance = client.get(f"/api/v1/customers/{customer.pk}/balance").json()["data"]
    assert balance["outstanding"] == "80000.00"

    archived = client.patch(
        f"/api/v1/customers/{customer.pk}",
        {"is_archived": True},
        format="json",
    )
    assert archived.status_code == 200
    archived_debtors = client.get("/api/v1/customers/debtors").json()["data"]
    assert archived_debtors[0]["is_archived"] is True
    assert archived_debtors[0]["outstanding"] == "80000.00"

    other_owner, _other_shop = make_tenant("Boshqa")
    assert _client(other_owner).get("/api/v1/customers/debtors").json()["data"] == []
