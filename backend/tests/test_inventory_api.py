"""Inventory REST API: purchases, stock, movements, adjustments, low stock, tenancy."""

from decimal import Decimal
from typing import Any
from uuid import uuid4

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import User
from catalog.models import Product
from catalog.services import archive_product, create_product
from inventory.models import Purchase, PurchasePayment, StockBalance, StockMovement
from shops.models import Shop
from shops.services.create_shop import create_shop_with_owner
from tests.factories import make_user

pytestmark = pytest.mark.django_db


def _tenant(name: str = "Baraka Savdo") -> tuple[User, Shop]:
    owner = make_user()
    shop = create_shop_with_owner(owner=owner, name=name)
    return owner, shop


def _client(user: User) -> APIClient:
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def _product(shop: Shop, owner: User, name: str = "Shakar") -> Product:
    return create_product(
        shop,
        owner,
        name=name,
        sku=f"SKU-{name}",
        barcode=f"BC-{name}",
        cost_price=Decimal("9000.00"),
        retail_price=Decimal("12000.00"),
        min_stock=Decimal("5.000"),
    )


def _purchase(
    client: APIClient,
    product_id: Any,
    *,
    quantity: str = "10",
    unit_cost: str = "9000.00",
    update_cost: bool = False,
    supplier_id: Any = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "items": [
            {
                "product_id": str(product_id),
                "quantity": quantity,
                "unit_cost": unit_cost,
            }
        ],
        "update_cost": update_cost,
        "note": "Birinchi partiya",
    }
    if supplier_id:
        payload["supplier_id"] = str(supplier_id)
    response = client.post("/api/v1/purchases", payload, format="json")
    assert response.status_code == 201, response.json()
    return response.json()["data"]


def test_inventory_endpoints_require_authentication() -> None:
    client = APIClient()
    for method, path, payload in (
        ("get", "/api/v1/stock", None),
        ("get", "/api/v1/stock/movements", None),
        ("get", "/api/v1/stock/low", None),
        ("get", "/api/v1/purchases", None),
        ("post", "/api/v1/purchases", {"items": []}),
        (
            "post",
            "/api/v1/purchases/00000000-0000-0000-0000-000000000000/payments",
            {
                "operation_id": "00000000-0000-0000-0000-000000000001",
                "method": "cash",
                "amount": "1000.00",
            },
        ),
        ("post", "/api/v1/stock/adjustments", {"product_id": "x"}),
    ):
        response = getattr(client, method)(path, payload, format="json")
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "auth_required"


def test_purchase_api_flow_and_optional_cost_update() -> None:
    owner, shop = _tenant()
    client = _client(owner)
    product = _product(shop, owner)
    supplier = client.post("/api/v1/suppliers", {"name": "Oloy"}, format="json").json()["data"]

    purchase = _purchase(
        client,
        product.id,
        quantity="10",
        unit_cost="9500.00",
        supplier_id=supplier["id"],
    )

    year = timezone.localtime(timezone.now()).year
    assert purchase["number"] == f"P-{year}-000001"
    assert purchase["supplier"] == supplier["id"]
    assert purchase["supplier_name"] == "Oloy"
    assert purchase["total_amount"] == "95000.00"
    assert purchase["cost_updated"] is False
    assert purchase["note"] == "Birinchi partiya"
    assert purchase["items"][0]["product"]["name"] == "Shakar"
    assert "unit_name" not in purchase["items"][0]["product"]
    assert purchase["items"][0]["quantity"] == "10.000"
    assert purchase["items"][0]["unit_cost"] == "9500.00"
    assert purchase["items"][0]["line_total"] == "95000.00"

    # Cost is NOT updated without explicit confirmation (BR-INV-06).
    product.refresh_from_db()
    assert product.cost_price == 9000

    listed = client.get("/api/v1/purchases").json()
    assert [p["id"] for p in listed["data"]] == [purchase["id"]]
    assert listed["page"]["has_more"] is False
    detail = client.get(f"/api/v1/purchases/{purchase['id']}").json()["data"]
    assert detail["id"] == purchase["id"]

    confirmed = _purchase(client, product.id, quantity="2", unit_cost="9800.00", update_cost=True)
    assert confirmed["cost_updated"] is True
    product.refresh_from_db()
    assert product.cost_price == 9800


def test_purchase_api_validation_errors() -> None:
    owner, shop = _tenant()
    client = _client(owner)
    product = _product(shop, owner)
    other_owner, other_shop = _tenant("Boshqa")
    foreign = _product(other_shop, other_owner, name="Foreign")

    empty = client.post("/api/v1/purchases", {"items": []}, format="json")
    assert empty.status_code == 422
    assert empty.json()["error"]["code"] == "validation_error"

    zero = client.post(
        "/api/v1/purchases",
        {"items": [{"product_id": str(product.id), "quantity": "0", "unit_cost": "100.00"}]},
        format="json",
    )
    assert zero.status_code == 422

    negative = client.post(
        "/api/v1/purchases",
        {"items": [{"product_id": str(product.id), "quantity": "1", "unit_cost": "-1.00"}]},
        format="json",
    )
    assert negative.status_code == 422

    foreign_response = client.post(
        "/api/v1/purchases",
        {"items": [{"product_id": str(foreign.id), "quantity": "1", "unit_cost": "100.00"}]},
        format="json",
    )
    assert foreign_response.status_code == 404

    unknown_supplier = client.post(
        "/api/v1/purchases",
        {
            "items": [{"product_id": str(product.id), "quantity": "1", "unit_cost": "100.00"}],
            "supplier_id": "00000000-0000-0000-0000-000000000000",
        },
        format="json",
    )
    assert unknown_supplier.status_code == 404

    assert Purchase.objects.filter(shop=shop).count() == 0
    assert StockMovement.objects.filter(shop=shop).count() == 0


def test_purchase_api_partial_payments_snapshots_and_installments() -> None:
    owner, shop = _tenant()
    client = _client(owner)
    product = _product(shop, owner, "Shakar")
    Product.objects.filter(pk=product.pk).update(pack_size=6)
    supplier = client.post("/api/v1/suppliers", {"name": "Oloy"}, format="json").json()["data"]

    response = client.post(
        "/api/v1/purchases",
        {
            "supplier_id": supplier["id"],
            "paid_amount": "5000.00",
            "payment_method": "transfer",
            "items": [
                {
                    "product_id": str(product.id),
                    "quantity": "2",
                    "unit_cost": "9000.00",
                }
            ],
        },
        format="json",
    )
    assert response.status_code == 201, response.json()
    purchase = response.json()["data"]
    assert purchase["total_amount"] == "18000.00"
    assert purchase["paid_amount"] == "5000.00"
    assert purchase["outstanding"] == "13000.00"
    assert purchase["payments"] == [
        {
            "id": purchase["payments"][0]["id"],
            "amount": "5000.00",
            "method": "transfer",
            "paid_at": purchase["payments"][0]["paid_at"],
            "created_at": purchase["payments"][0]["created_at"],
        }
    ]
    assert purchase["items"][0]["product_name"] == "Shakar"
    assert purchase["items"][0]["pack_size"] == 6

    # Changing the product later must not rewrite purchase history snapshots.
    Product.objects.filter(pk=product.pk).update(name="Boshqa nom", pack_size=12)
    fetched = client.get(f"/api/v1/purchases/{purchase['id']}").json()["data"]
    assert fetched["items"][0]["product_name"] == "Shakar"
    assert fetched["items"][0]["pack_size"] == 6

    operation_id = str(uuid4())
    payment_url = f"/api/v1/purchases/{purchase['id']}/payments"
    payload = {"operation_id": operation_id, "method": "cash", "amount": "13000.00"}
    paid = client.post(
        payment_url,
        payload,
        format="json",
        HTTP_IDEMPOTENCY_KEY=operation_id,
    )
    assert paid.status_code == 201, paid.json()
    paid_data = paid.json()["data"]
    assert paid_data["paid_amount"] == "18000.00"
    assert paid_data["outstanding"] == "0.00"
    assert paid_data["dedupe"] is False
    assert len(paid_data["payments"]) == 2

    duplicate = client.post(
        payment_url,
        payload,
        format="json",
        HTTP_IDEMPOTENCY_KEY=operation_id,
    )
    assert duplicate.status_code == 200
    assert duplicate.json()["data"]["dedupe"] is True
    assert len(duplicate.json()["data"]["payments"]) == 2

    overpay_op = str(uuid4())
    overpay = client.post(
        payment_url,
        {"operation_id": overpay_op, "method": "cash", "amount": "1.00"},
        format="json",
        HTTP_IDEMPOTENCY_KEY=overpay_op,
    )
    assert overpay.status_code == 409
    assert overpay.json()["error"]["code"] == "overpayment_rejected"
    assert PurchasePayment.objects.filter(purchase_id=purchase["id"]).count() == 2


def test_purchase_api_rejects_credit_without_supplier_and_initial_overpayment() -> None:
    owner, shop = _tenant()
    client = _client(owner)
    product = _product(shop, owner)
    supplier = client.post("/api/v1/suppliers", {"name": "Oloy"}, format="json").json()["data"]
    items = [{"product_id": str(product.id), "quantity": "1", "unit_cost": "9000.00"}]

    without_supplier = client.post(
        "/api/v1/purchases",
        {"items": items, "paid_amount": "5000.00"},
        format="json",
    )
    assert without_supplier.status_code == 422
    assert without_supplier.json()["error"]["details"] == {"field": "supplier_id"}

    overpayment = client.post(
        "/api/v1/purchases",
        {
            "supplier_id": supplier["id"],
            "items": items,
            "paid_amount": "9000.01",
        },
        format="json",
    )
    assert overpayment.status_code == 409
    assert overpayment.json()["error"]["code"] == "overpayment_rejected"
    assert Purchase.objects.filter(shop=shop).count() == 0
    assert PurchasePayment.objects.filter(shop=shop).count() == 0
    assert StockMovement.objects.filter(shop=shop).count() == 0


def test_stock_endpoints_and_adjustments() -> None:
    owner, shop = _tenant()
    client = _client(owner)
    sugar = _product(shop, owner, "Shakar")
    salt = _product(shop, owner, "Tuz")

    _purchase(client, sugar.id, quantity="10", unit_cost="9000.00")

    stock = {row["product"]["id"]: row for row in client.get("/api/v1/stock").json()["data"]}
    assert len(stock) == 2
    assert stock[str(sugar.id)]["product"] == {
        "id": str(sugar.id),
        "name": "Shakar",
        "pack_size": 1,
    }
    assert stock[str(sugar.id)]["quantity"] == "10.000"
    assert stock[str(sugar.id)]["location_name"] == "Asosiy ombor"
    # A freshly created product is visible with a zero balance.
    assert stock[str(salt.id)]["quantity"] == "0.000"

    # Low stock: sugar has 10 > 5, salt has 0 <= 5.
    low = client.get("/api/v1/stock/low").json()["data"]
    assert [row["id"] for row in low] == [str(salt.id)]
    assert low[0]["stock_quantity"] == "0.000"
    assert low[0]["min_stock"] == "5.000"

    adjusted = client.post(
        "/api/v1/stock/adjustments",
        {
            "product_id": str(sugar.id),
            "quantity_delta": "-6.000",
            "reason_code": "damage",
            "note": "Yorilgan",
        },
        format="json",
    )
    assert adjusted.status_code == 201, adjusted.json()
    movement = adjusted.json()["data"]
    assert movement["movement_type"] == "adjustment"
    assert movement["reason_code"] == "damage"
    assert movement["quantity_delta"] == "-6.000"
    assert movement["note"] == "Yorilgan"
    assert movement["product"]["id"] == str(sugar.id)

    # Now sugar (4 <= 5) is low as well.
    low_ids = {row["id"] for row in client.get("/api/v1/stock/low").json()["data"]}
    assert low_ids == {str(sugar.id), str(salt.id)}

    # Overdrawing stock is rejected and writes nothing.
    overdraw = client.post(
        "/api/v1/stock/adjustments",
        {
            "product_id": str(sugar.id),
            "quantity_delta": "-50.000",
            "reason_code": "loss",
        },
        format="json",
    )
    assert overdraw.status_code == 409
    assert overdraw.json()["error"]["code"] == "insufficient_stock"
    assert StockMovement.objects.filter(shop=shop, product=sugar).count() == 2
    assert StockBalance.objects.get(shop=shop, product=sugar).quantity == 4

    # Reason code is mandatory.
    missing_reason = client.post(
        "/api/v1/stock/adjustments",
        {"product_id": str(sugar.id), "quantity_delta": "1.000"},
        format="json",
    )
    assert missing_reason.status_code == 422

    bad_reason = client.post(
        "/api/v1/stock/adjustments",
        {"product_id": str(sugar.id), "quantity_delta": "1.000", "reason_code": "bogus"},
        format="json",
    )
    assert bad_reason.status_code == 422

    zero_delta = client.post(
        "/api/v1/stock/adjustments",
        {"product_id": str(sugar.id), "quantity_delta": "0.000", "reason_code": "found"},
        format="json",
    )
    assert zero_delta.status_code == 422

    movements = client.get("/api/v1/stock/movements").json()["data"]
    assert len(movements) == 2
    assert {m["movement_type"] for m in movements} == {"purchase", "adjustment"}
    purchase_movements = client.get("/api/v1/stock/movements?type=purchase").json()["data"]
    assert len(purchase_movements) == 1
    assert purchase_movements[0]["reference_type"] == "purchase"
    assert purchase_movements[0]["reference_id"] == movements[1]["reference_id"]
    by_product = client.get(f"/api/v1/stock/movements?product_id={sugar.id}").json()["data"]
    assert len(by_product) == 2
    today = timezone.localdate().isoformat()
    assert len(client.get(f"/api/v1/stock/movements?from={today}&to={today}").json()["data"]) == 2
    assert client.get("/api/v1/stock/movements?type=bogus").status_code == 422
    assert client.get("/api/v1/stock/movements?from=bad").status_code == 422


def test_stock_list_excludes_archived_products_but_keeps_their_movements() -> None:
    owner, shop = _tenant()
    client = _client(owner)
    active = _product(shop, owner, "Faol mahsulot")
    archived = _product(shop, owner, "Arxivlangan mahsulot")
    _purchase(client, archived.id, quantity="2", unit_cost="1000.00")
    archive_product(shop, owner, archived.id)

    stock_ids = {row["product"]["id"] for row in client.get("/api/v1/stock").json()["data"]}
    assert stock_ids == {str(active.id)}
    low_ids = {row["id"] for row in client.get("/api/v1/stock/low").json()["data"]}
    assert str(archived.id) not in low_ids

    # Ledger history stays visible for audit even after the product is archived.
    archived_movements = client.get(f"/api/v1/stock/movements?product_id={archived.id}").json()[
        "data"
    ]
    assert len(archived_movements) == 1
    assert archived_movements[0]["product"]["name"] == "Arxivlangan mahsulot"


def test_purchase_and_adjustment_api_reject_fractional_packs() -> None:
    owner, shop = _tenant()
    client = _client(owner)
    sugar = _product(shop, owner, "Shakar")

    for invalid in ("0.100", "0.001", "1.500", "0", "-1"):
        purchase = client.post(
            "/api/v1/purchases",
            {
                "items": [
                    {
                        "product_id": str(sugar.id),
                        "quantity": invalid,
                        "unit_cost": "9000.00",
                    }
                ]
            },
            format="json",
        )
        assert purchase.status_code == 422, (invalid, purchase.json())
        error = purchase.json()["error"]
        assert error["code"] == "invalid_quantity"
        assert error["details"] == {"field": "quantity"}

    for invalid_value in ("0.100", "0.001", "1.500", "0", "abc", None):
        adjustment = client.post(
            "/api/v1/stock/adjustments",
            {
                "product_id": str(sugar.id),
                "quantity_delta": invalid_value,
                "reason_code": "found",
            },
            format="json",
        )
        assert adjustment.status_code == 422, (invalid_value, adjustment.json())
        assert adjustment.json()["error"]["code"] == "invalid_quantity"
        assert adjustment.json()["error"]["details"] == {"field": "quantity_delta"}

    assert Purchase.objects.filter(shop=shop).count() == 0
    assert StockMovement.objects.filter(shop=shop).count() == 0
    assert StockBalance.objects.get(shop=shop, product=sugar).quantity == Decimal("0.000")

    created = client.post(
        "/api/v1/purchases",
        {
            "items": [
                {
                    "product_id": str(sugar.id),
                    "quantity": "3",
                    "unit_cost": "9000.00",
                }
            ]
        },
        format="json",
    )
    assert created.status_code == 201, created.json()
    assert created.json()["data"]["items"][0]["quantity"] == "3.000"
    assert StockBalance.objects.get(shop=shop, product=sugar).quantity == Decimal("3.000")

    too_much = client.post(
        "/api/v1/stock/adjustments",
        {
            "product_id": str(sugar.id),
            "quantity_delta": "-4",
            "reason_code": "loss",
        },
        format="json",
    )
    assert too_much.status_code == 409
    assert too_much.json()["error"]["code"] == "insufficient_stock"

    adjusted = client.post(
        "/api/v1/stock/adjustments",
        {
            "product_id": str(sugar.id),
            "quantity_delta": "-2",
            "reason_code": "damage",
        },
        format="json",
    )
    assert adjusted.status_code == 201, adjusted.json()
    assert StockBalance.objects.get(shop=shop, product=sugar).quantity == Decimal("1.000")


def test_stock_movements_api_is_cursor_paginated() -> None:
    owner, shop = _tenant()
    client = _client(owner)
    sugar = _product(shop, owner)
    _purchase(client, sugar.id, quantity="10")
    for index in range(4):
        adjusted = client.post(
            "/api/v1/stock/adjustments",
            {
                "product_id": str(sugar.id),
                "quantity_delta": "1",
                "reason_code": "found",
                "note": f"adjustment-{index}",
            },
            format="json",
        )
        assert adjusted.status_code == 201, adjusted.json()

    first = client.get("/api/v1/stock/movements?limit=2")
    assert first.status_code == 200
    first_body = first.json()
    assert len(first_body["data"]) == 2
    assert first_body["page"]["has_more"] is True
    assert first_body["page"]["next_cursor"] is not None

    second = client.get(
        f"/api/v1/stock/movements?limit=2&cursor={first_body['page']['next_cursor']}"
    ).json()
    assert len(second["data"]) == 2
    assert second["page"]["has_more"] is True
    assert second["page"]["next_cursor"] is not None

    third = client.get(
        f"/api/v1/stock/movements?limit=2&cursor={second['page']['next_cursor']}"
    ).json()
    assert len(third["data"]) == 1
    assert third["page"] == {"next_cursor": None, "has_more": False}

    ids = [row["id"] for row in first_body["data"] + second["data"] + third["data"]]
    assert len(ids) == 5
    assert len(set(ids)) == 5


def test_cross_tenant_inventory_access_is_404() -> None:
    owner_a, shop_a = _tenant("Shop A")
    owner_b, shop_b = _tenant("Shop B")
    client_a = _client(owner_a)
    client_b = _client(owner_b)

    product = _product(shop_a, owner_a)
    purchase = _purchase(client_a, product.id)
    client_a.post(
        "/api/v1/stock/adjustments",
        {"product_id": str(product.id), "quantity_delta": "-1.000", "reason_code": "loss"},
        format="json",
    )
    movements = StockMovement.objects.filter(shop=shop_a)
    movement_count = movements.count()
    balance_quantity = StockBalance.objects.get(shop=shop_a, product=product).quantity

    # Shop B sees none of A's rows.
    assert client_b.get("/api/v1/stock").json()["data"] == []
    assert client_b.get("/api/v1/stock/movements").json()["data"] == []
    assert client_b.get("/api/v1/purchases").json()["data"] == []
    assert client_b.get("/api/v1/stock/low").json()["data"] == []

    checks = [
        ("get", f"/api/v1/purchases/{purchase['id']}", None),
        ("get", f"/api/v1/stock/movements?product_id={product.id}", None),
        (
            "post",
            "/api/v1/stock/adjustments",
            {"product_id": str(product.id), "quantity_delta": "1.000", "reason_code": "found"},
        ),
        (
            "post",
            "/api/v1/purchases",
            {
                "items": [
                    {"product_id": str(product.id), "quantity": "1.000", "unit_cost": "100.00"}
                ]
            },
        ),
    ]
    for method, path, payload in checks:
        response = getattr(client_b, method)(path, payload, format="json")
        assert response.status_code == 404, (method, path, response.status_code, response.content)
        assert response.json()["error"]["code"] == "not_found"

    payment_op = str(uuid4())
    cross_payment = client_b.post(
        f"/api/v1/purchases/{purchase['id']}/payments",
        {"operation_id": payment_op, "method": "cash", "amount": "1000.00"},
        format="json",
        HTTP_IDEMPOTENCY_KEY=payment_op,
    )
    assert cross_payment.status_code == 404

    # Tenant A state is untouched.
    assert StockMovement.objects.filter(shop=shop_a).count() == movement_count
    assert StockBalance.objects.get(shop=shop_a, product=product).quantity == balance_quantity
    assert StockBalance.objects.filter(shop=shop_b).count() == 0
