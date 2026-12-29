"""Sales, payments and receipt REST API: idempotency, errors, filters, tenancy."""

import logging
import time
from datetime import timedelta
from decimal import Decimal
from typing import Any
from uuid import uuid4

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import Role, User
from customers.services import create_customer
from inventory.models import StockBalance, StockMovement
from sales.models import Payment, Sale
from sales.services import add_payment, create_sale, get_sale
from tests.factories import make_membership, make_user
from tests.helpers_sales import line, make_product, make_tenant

pytestmark = pytest.mark.django_db


def _client(user: User) -> APIClient:
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def _post_sale(
    client: APIClient,
    payload: dict[str, Any],
    *,
    key: Any = None,
) -> Any:
    header = payload.get("operation_id") if key is None else key
    headers: dict[str, Any] = {}
    if header is not None:
        headers["HTTP_IDEMPOTENCY_KEY"] = str(header)
    return client.post("/api/v1/sales", payload, format="json", **headers)


def _post_payment(
    client: APIClient,
    sale_id: Any,
    payload: dict[str, Any],
    *,
    key: Any = None,
) -> Any:
    header = payload.get("operation_id") if key is None else key
    headers: dict[str, Any] = {}
    if header is not None:
        headers["HTTP_IDEMPOTENCY_KEY"] = str(header)
    return client.post(
        f"/api/v1/sales/{sale_id}/payments",
        payload,
        format="json",
        **headers,
    )


def test_sales_and_payments_endpoints_require_authentication() -> None:
    client = APIClient()
    some_id = uuid4()
    for method, path, payload in (
        ("get", "/api/v1/sales", None),
        ("post", "/api/v1/sales", {}),
        ("get", f"/api/v1/sales/{some_id}", None),
        ("get", f"/api/v1/sales/{some_id}/receipt", None),
        ("post", f"/api/v1/sales/{some_id}/payments", {}),
        ("get", "/api/v1/sales/by-customer", None),
        ("get", "/api/v1/payments", None),
        ("post", f"/api/v1/payments/{some_id}/reverse", {"reason": "x"}),
    ):
        response = getattr(client, method)(path, payload, format="json")
        assert response.status_code == 401, path
        assert response.json()["error"]["code"] == "auth_required"


def test_sales_by_customer_groups_and_paginates_once_per_customer() -> None:
    owner, shop = make_tenant("Baraka")
    client = _client(owner)
    product = make_product(shop, owner, "pachka mahsulot", retail="100000.00", stock="20.000")
    aziz = create_customer(shop, owner, name="Aziz Karimov", phone="901234567")
    bekzod = create_customer(shop, owner, name="Bekzod Karimov", phone="901234568")

    aziz_first, _ = create_sale(
        shop,
        owner,
        operation_id=uuid4(),
        customer_id=aziz.pk,
        items=[line(product, "1")],
        payments=[{"method": "cash", "amount": Decimal("50000.00")}],
    )
    aziz_second, _ = create_sale(
        shop,
        owner,
        operation_id=uuid4(),
        customer_id=aziz.pk,
        items=[line(product, "1")],
        payments=[{"method": "cash", "amount": Decimal("50000.00")}],
    )
    create_sale(
        shop,
        owner,
        operation_id=uuid4(),
        customer_id=bekzod.pk,
        items=[line(product, "1")],
        payments=[{"method": "cash", "amount": Decimal("100000.00")}],
    )
    create_sale(
        shop,
        owner,
        operation_id=uuid4(),
        items=[line(product, "1")],
        payments=[{"method": "cash", "amount": Decimal("100000.00")}],
    )
    anonymous_latest, _ = create_sale(
        shop,
        owner,
        operation_id=uuid4(),
        items=[line(product, "1")],
        payments=[{"method": "cash", "amount": Decimal("100000.00")}],
    )

    response = client.get("/api/v1/sales/by-customer?limit=20")
    assert response.status_code == 200
    body = response.json()
    rows = body["data"]
    assert len(rows) == 3

    aziz_rows = [row for row in rows if row["customer_id"] == str(aziz.pk)]
    assert len(aziz_rows) == 1
    aziz_row = aziz_rows[0]
    assert aziz_row["customer_name"] == "Aziz Karimov"
    assert aziz_row["customer_phone"] == "+998901234567"
    assert aziz_row["sales_count"] == 2
    assert aziz_row["total_amount"] == "200000.00"
    assert aziz_row["paid_amount"] == "100000.00"
    assert aziz_row["refunded_amount"] == "0.00"
    assert aziz_row["outstanding"] == "100000.00"
    assert aziz_row["last_sale_id"] == str(aziz_second.pk)
    assert aziz_row["last_sale_at"]

    bekzod_row = next(row for row in rows if row["customer_id"] == str(bekzod.pk))
    assert bekzod_row["sales_count"] == 1
    assert bekzod_row["outstanding"] == "0.00"

    walkin_rows = [row for row in rows if row["customer_id"] is None]
    assert len(walkin_rows) == 1
    walkin = walkin_rows[0]
    assert walkin["customer_name"] is None
    assert walkin["customer_phone"] is None
    assert walkin["sales_count"] == 2
    assert walkin["total_amount"] == "200000.00"
    assert walkin["paid_amount"] == "200000.00"
    assert walkin["outstanding"] == "0.00"
    assert walkin["last_sale_id"] == str(anonymous_latest.pk)

    # Search is applied before grouping and still yields one row for the customer.
    found = client.get("/api/v1/sales/by-customer?q=Aziz").json()["data"]
    assert [row["customer_id"] for row in found] == [str(aziz.pk)]

    # One-page cursor traversal returns each grouped row exactly once.
    first = client.get("/api/v1/sales/by-customer?limit=1").json()
    assert len(first["data"]) == 1
    assert first["page"]["has_more"] is True
    second = client.get(
        f"/api/v1/sales/by-customer?limit=1&cursor={first['page']['next_cursor']}"
    ).json()
    assert len(second["data"]) == 1
    assert second["page"]["has_more"] is True
    third = client.get(
        f"/api/v1/sales/by-customer?limit=1&cursor={second['page']['next_cursor']}"
    ).json()
    assert len(third["data"]) == 1
    assert third["page"] == {"next_cursor": None, "has_more": False}
    keys = [
        row["customer_id"] or "walk-in" for row in first["data"] + second["data"] + third["data"]
    ]
    assert len(set(keys)) == 3

    # Payment updates are reflected in the grouped balance.
    add_payment(
        shop,
        owner,
        aziz_first.pk,
        operation_id=uuid4(),
        method="cash",
        amount=Decimal("25000.00"),
    )
    after_payment = client.get("/api/v1/sales/by-customer?q=Aziz").json()["data"][0]
    assert after_payment["paid_amount"] == "125000.00"
    assert after_payment["outstanding"] == "75000.00"


def test_full_sale_payment_receipt_and_reversal_api_flow(caplog: pytest.LogCaptureFixture) -> None:
    owner, shop = make_tenant("Baraka Savdo")
    product = make_product(
        shop,
        owner,
        "Shakar",
        cost="8000.00",
        retail="10000.00",
        wholesale="9000.00",
        stock="10.000",
    )
    client = _client(owner)

    created_customer = client.post(
        "/api/v1/customers",
        {"name": "Aziz Karimov", "phone": "901234567", "note": "Doimiy"},
        format="json",
    )
    assert created_customer.status_code == 201
    customer_id = created_customer.json()["data"]["id"]

    operation_id = uuid4()
    payload: dict[str, Any] = {
        "operation_id": str(operation_id),
        "customer_id": customer_id,
        "sale_type": "mixed",
        "note": "Birinchi sotuv",
        "sale_discount": {"type": "amount", "value": "500.00"},
        "items": [
            {
                "product_id": str(product.id),
                "quantity": "2.000",
                "pricing_mode": "retail",
                "custom_price": None,
                "discount": {"type": "percent", "value": "5.00"},
                # Client-supplied money is ignored (BR-MON-06).
                "unit_price": "999999.00",
                "unit_cost": "1.00",
                "total_amount": "1.00",
            }
        ],
        "payments": [
            {"method": "cash", "amount": "10000.00"},
            {"method": "card", "amount": "5000.00"},
        ],
        "total_amount": "1.00",
        "paid_amount": "1.00",
        "shop_id": str(shop.id),
    }
    caplog.set_level(logging.WARNING, logger="sales.views")

    response = _post_sale(client, payload)
    assert response.status_code == 201, response.json()
    data = response.json()["data"]
    sale_id = data["id"]
    assert data["dedupe"] is False
    assert data["number"].startswith("S-") and data["number"].endswith("-000001")
    assert data["sale_type"] == "mixed"
    assert data["status"] == "completed"
    assert data["note"] == "Birinchi sotuv"
    assert data["customer_id"] == customer_id
    assert data["customer_name"] == "Aziz Karimov"
    assert data["customer_phone"] == "+998901234567"
    assert data["subtotal"] == "19000.00"
    assert data["line_discount_amount"] == "1000.00"
    assert data["sale_discount_type"] == "amount"
    assert data["sale_discount_value"] == "500.00"
    assert data["sale_discount_amount"] == "500.00"
    assert data["total_amount"] == "18500.00"
    assert data["paid_amount"] == "15000.00"
    assert data["refunded_amount"] == "0.00"
    assert data["outstanding"] == "3500.00"
    assert data["returns"] == []
    assert Decimal(data["paid_amount"]) + Decimal(data["refunded_amount"]) + Decimal(
        data["outstanding"]
    ) == Decimal(data["total_amount"])

    item = data["items"][0]
    assert item["product_name"] == "Shakar"
    assert item["unit_name"] == "pachka"
    assert item["quantity"] == "2.000"
    assert item["unit_price"] == "10000.00"
    assert item["unit_cost"] == "8000.00"
    assert item["pricing_mode"] == "retail"
    assert item["gross_amount"] == "20000.00"
    assert item["discount_type"] == "percent"
    assert item["discount_value"] == "5.00"
    assert item["discount_amount"] == "1000.00"
    assert item["line_total"] == "19000.00"

    assert [p["method"] for p in data["payments"]] == ["cash", "card"]
    assert [p["amount"] for p in data["payments"]] == ["10000.00", "5000.00"]
    assert any("sale_client_totals_ignored" in record.getMessage() for record in caplog.records)
    assert Sale.objects.filter(shop=shop).count() == 1
    assert Payment.objects.filter(shop=shop, sale_id=sale_id).count() == 2
    assert StockMovement.objects.filter(shop=shop, reference_type="sale").count() == 1
    assert StockBalance.objects.get(shop=shop, product=product).quantity == Decimal("8.000")

    # Idempotent replay: 200, dedupe true, no side effects.
    replay = _post_sale(client, payload)
    assert replay.status_code == 200, replay.json()
    replay_data = replay.json()["data"]
    assert replay_data["dedupe"] is True
    assert replay_data["id"] == sale_id
    assert replay_data["number"] == data["number"]
    assert replay_data["total_amount"] == "18500.00"
    assert Sale.objects.filter(shop=shop).count() == 1
    assert Payment.objects.filter(shop=shop, sale_id=sale_id).count() == 2
    assert StockBalance.objects.get(shop=shop, product=product).quantity == Decimal("8.000")

    detail = client.get(f"/api/v1/sales/{sale_id}")
    assert detail.status_code == 200
    assert detail.json()["data"]["id"] == sale_id
    assert "dedupe" not in detail.json()["data"]

    listing = client.get("/api/v1/sales")
    assert listing.status_code == 200
    listing_body = listing.json()
    assert [row["id"] for row in listing_body["data"]] == [sale_id]
    assert listing_body["data"][0]["outstanding"] == "3500.00"
    assert listing_body["page"] == {"next_cursor": None, "has_more": False}
    assert [
        row["id"] for row in client.get(f"/api/v1/sales?customer_id={customer_id}").json()["data"]
    ] == [sale_id]
    assert len(client.get("/api/v1/sales?status=completed&q=Aziz").json()["data"]) == 1
    assert len(client.get(f"/api/v1/sales?q={data['number']}").json()["data"]) == 1
    assert client.get("/api/v1/sales?status=returned").json()["data"] == []

    receipt = client.get(f"/api/v1/sales/{sale_id}/receipt")
    assert receipt.status_code == 200
    receipt_data = receipt.json()["data"]
    assert receipt_data["shop"] == {"name": "Baraka Savdo"}
    assert receipt_data["number"] == data["number"]
    assert receipt_data["total_amount"] == "18500.00"
    assert receipt_data["outstanding"] == "3500.00"
    assert receipt_data["items"][0]["product_name"] == "Shakar"
    assert receipt_data["items"][0]["line_total"] == "19000.00"
    assert len(receipt_data["payments"]) == 2
    assert receipt_data["footer"] == "Ichki kvitansiya (fiskal emas)"

    # Adding a partial payment (idempotent).
    payment_op = uuid4()
    payment_payload = {
        "operation_id": str(payment_op),
        "method": "cash",
        "amount": "3500.00",
    }
    paid = _post_payment(client, sale_id, payment_payload)
    assert paid.status_code == 201, paid.json()
    paid_data = paid.json()["data"]
    assert paid_data["dedupe"] is False
    assert paid_data["paid_amount"] == "18500.00"
    assert paid_data["outstanding"] == "0.00"
    assert len(paid_data["payments"]) == 3

    paid_replay = _post_payment(client, sale_id, payment_payload)
    assert paid_replay.status_code == 200
    assert paid_replay.json()["data"]["dedupe"] is True
    assert len(paid_replay.json()["data"]["payments"]) == 3

    overpay = _post_payment(
        client,
        sale_id,
        {"operation_id": str(uuid4()), "method": "card", "amount": "1.00"},
    )
    assert overpay.status_code == 409
    assert overpay.json()["error"]["code"] == "overpayment_rejected"

    balance = client.get(f"/api/v1/customers/{customer_id}/balance")
    assert balance.status_code == 200
    assert balance.json()["data"] == {
        "customer_id": customer_id,
        "sales_count": 1,
        "total_sales": "18500.00",
        "paid_amount": "18500.00",
        "refunded_amount": "0.00",
        "outstanding": "0.00",
    }
    assert [
        row["id"] for row in client.get(f"/api/v1/customers/{customer_id}/sales").json()["data"]
    ] == [sale_id]
    assert len(client.get(f"/api/v1/customers/{customer_id}/payments").json()["data"]) == 3

    cash_payments = client.get("/api/v1/payments?method=cash").json()
    assert len(cash_payments["data"]) == 2
    assert {row["method"] for row in cash_payments["data"]} == {"cash"}
    assert {row["method"] for row in client.get("/api/v1/payments?method=card").json()["data"]} == {
        "card"
    }
    assert len(client.get(f"/api/v1/payments?sale_id={sale_id}").json()["data"]) == 3

    # Reversal creates a new row, updates sale balance, never deletes.
    first_payment_id = data["payments"][0]["id"]
    reversed_response = client.post(
        f"/api/v1/payments/{first_payment_id}/reverse",
        {"reason": "Xato to'lov"},
        format="json",
    )
    assert reversed_response.status_code == 201, reversed_response.json()
    reversal = reversed_response.json()["data"]
    assert reversal["reversal_of_id"] == first_payment_id
    assert reversal["is_reversal"] is True
    assert reversal["reason"] == "Xato to'lov"
    assert reversal["amount"] == "10000.00"
    assert reversal["sale_id"] == sale_id
    assert reversal["sale_outstanding"] == "10000.00"

    after_reversal = client.get(f"/api/v1/sales/{sale_id}").json()["data"]
    assert after_reversal["paid_amount"] == "8500.00"
    assert after_reversal["outstanding"] == "10000.00"
    assert len(after_reversal["payments"]) == 4
    assert after_reversal["payments"][-1]["is_reversal"] is True
    assert Decimal(after_reversal["paid_amount"]) + Decimal(
        after_reversal["refunded_amount"]
    ) + Decimal(after_reversal["outstanding"]) == Decimal(after_reversal["total_amount"])
    assert len(client.get(f"/api/v1/payments?sale_id={sale_id}").json()["data"]) == 4

    duplicate_reversal = client.post(
        f"/api/v1/payments/{first_payment_id}/reverse",
        {"reason": "Yana"},
        format="json",
    )
    assert duplicate_reversal.status_code == 409
    assert duplicate_reversal.json()["error"]["code"] == "payment_already_reversed"

    reversal_of_reversal = client.post(
        f"/api/v1/payments/{reversal['id']}/reverse",
        {"reason": "Yana"},
        format="json",
    )
    assert reversal_of_reversal.status_code == 409
    assert reversal_of_reversal.json()["error"]["code"] == "reversal_not_allowed"

    blank_reason = client.post(
        f"/api/v1/payments/{first_payment_id}/reverse",
        {"reason": "   "},
        format="json",
    )
    assert blank_reason.status_code == 422
    assert blank_reason.json()["error"]["code"] == "validation_error"

    final_balance = client.get(f"/api/v1/customers/{customer_id}/balance").json()["data"]
    assert final_balance["paid_amount"] == "8500.00"
    assert final_balance["outstanding"] == "10000.00"


def test_operation_id_header_is_required_and_must_match_body() -> None:
    owner, shop = make_tenant("Baraka")
    product = make_product(shop, owner, "Shakar", retail="10000.00", stock="10.000")
    client = _client(owner)
    operation_id = uuid4()
    payload: dict[str, Any] = {
        "operation_id": str(operation_id),
        "items": [{"product_id": str(product.id), "quantity": "1.000"}],
        "payments": [{"method": "cash", "amount": "10000.00"}],
    }

    missing_header = client.post("/api/v1/sales", payload, format="json")
    assert missing_header.status_code == 422
    assert missing_header.json()["error"]["code"] == "validation_error"

    bad_header = client.post(
        "/api/v1/sales",
        payload,
        format="json",
        HTTP_IDEMPOTENCY_KEY="not-a-uuid",
    )
    assert bad_header.status_code == 422

    mismatched = _post_sale(client, payload, key=uuid4())
    assert mismatched.status_code == 422
    assert mismatched.json()["error"]["code"] == "validation_error"

    body_missing_op = dict(payload)
    body_missing_op.pop("operation_id")
    no_body_op = client.post(
        "/api/v1/sales",
        body_missing_op,
        format="json",
        HTTP_IDEMPOTENCY_KEY=str(operation_id),
    )
    assert no_body_op.status_code == 422
    assert Sale.objects.filter(shop=shop).count() == 0

    created = _post_sale(client, payload)
    assert created.status_code == 201
    sale_id = created.json()["data"]["id"]
    payment_payload = {
        "operation_id": str(uuid4()),
        "method": "cash",
        "amount": "1.00",
    }
    payment_missing_header = client.post(
        f"/api/v1/sales/{sale_id}/payments",
        payment_payload,
        format="json",
    )
    assert payment_missing_header.status_code == 422
    payment_mismatch = _post_payment(client, sale_id, payment_payload, key=uuid4())
    assert payment_mismatch.status_code == 422
    assert Payment.objects.filter(sale_id=sale_id).count() == 1


def test_sale_creation_error_codes() -> None:
    owner, shop = make_tenant("Baraka")
    product = make_product(shop, owner, "Shakar", retail="10000.00", stock="1.000")
    client = _client(owner)

    def payload(**overrides: Any) -> dict[str, Any]:
        base: dict[str, Any] = {
            "operation_id": str(uuid4()),
            "items": [
                {
                    "product_id": str(product.id),
                    "quantity": "2.000",
                    "pricing_mode": "retail",
                }
            ],
            "payments": [{"method": "cash", "amount": "20000.00"}],
        }
        base.update(overrides)
        return base

    insufficient = _post_sale(client, payload())
    assert insufficient.status_code == 409
    error = insufficient.json()["error"]
    assert error["code"] == "insufficient_stock"
    assert error["details"]["product_id"] == str(product.id)
    assert Decimal(error["details"]["available"]) == Decimal("1")

    # Debt without a customer.
    debt_payload = payload(
        items=[{"product_id": str(product.id), "quantity": "1.000", "pricing_mode": "retail"}],
        payments=[],
    )
    debt = _post_sale(client, debt_payload)
    assert debt.status_code == 422
    assert debt.json()["error"]["code"] == "customer_required"

    overpay_payload = payload(
        items=[{"product_id": str(product.id), "quantity": "1.000", "pricing_mode": "retail"}],
        payments=[{"method": "cash", "amount": "10000.01"}],
    )
    overpay = _post_sale(client, overpay_payload)
    assert overpay.status_code == 409
    assert overpay.json()["error"]["code"] == "overpayment_rejected"

    zero_qty = payload(
        items=[{"product_id": str(product.id), "quantity": "0.000", "pricing_mode": "retail"}]
    )
    assert _post_sale(client, zero_qty).status_code == 422

    negative_qty = payload(
        items=[{"product_id": str(product.id), "quantity": "-1.000", "pricing_mode": "retail"}]
    )
    assert _post_sale(client, negative_qty).status_code == 422

    empty_items = payload(items=[])
    assert _post_sale(client, empty_items).status_code == 422

    line_discount_too_big = payload(
        items=[
            {
                "product_id": str(product.id),
                "quantity": "1.000",
                "pricing_mode": "retail",
                "discount": {"type": "amount", "value": "10000.01"},
            }
        ]
    )
    assert _post_sale(client, line_discount_too_big).status_code == 422

    sale_discount_too_big = payload(
        items=[{"product_id": str(product.id), "quantity": "1.000", "pricing_mode": "retail"}],
        sale_discount={"type": "percent", "value": "101.00"},
    )
    assert _post_sale(client, sale_discount_too_big).status_code == 422

    assert Sale.objects.filter(shop=shop).count() == 0


def test_sale_api_rejects_fractional_and_zero_packs_and_snapshots_pack_size() -> None:
    owner, shop = make_tenant("Baraka")
    product = make_product(
        shop,
        owner,
        "Shakar",
        retail="10000.00",
        stock="10.000",
        pack_size=10,
    )
    client = _client(owner)

    def payload(quantity: Any) -> dict[str, Any]:
        return {
            "operation_id": str(uuid4()),
            "items": [
                {
                    "product_id": str(product.id),
                    "quantity": quantity,
                    "pricing_mode": "retail",
                }
            ],
            "payments": [{"method": "cash", "amount": "20000.00"}],
        }

    for invalid in ("0.100", "0.001", "1.500", "2.333", "0", "-1", "abc", None):
        response = _post_sale(client, payload(invalid))
        assert response.status_code == 422, (invalid, response.json())
        error = response.json()["error"]
        assert error["code"] == "invalid_quantity"
        assert error["details"] == {"field": "quantity"}
    assert Sale.objects.filter(shop=shop).count() == 0
    assert StockMovement.objects.filter(shop=shop, reference_type="sale").count() == 0
    assert StockBalance.objects.get(shop=shop, product=product).quantity == Decimal("10.000")

    created = _post_sale(client, payload("2"))
    assert created.status_code == 201, created.json()
    data = created.json()["data"]
    assert data["items"][0]["pack_size"] == 10
    assert data["items"][0]["quantity"] == "2.000"
    assert data["total_amount"] == "20000.00"
    receipt = client.get(f"/api/v1/sales/{data['id']}/receipt").json()["data"]
    assert receipt["items"][0]["pack_size"] == 10
    assert receipt["items"][0]["quantity"] == "2.000"


def test_price_missing_and_snapshot_modes() -> None:
    owner, shop = make_tenant("Baraka")
    no_price = make_product(
        shop,
        owner,
        "Narxsiz",
        cost="1000.00",
        retail="0.00",
        wholesale="9000.00",
        stock="5.000",
    )
    client = _client(owner)
    response = _post_sale(
        client,
        {
            "operation_id": str(uuid4()),
            "items": [
                {"product_id": str(no_price.id), "quantity": "1.000", "pricing_mode": "retail"}
            ],
        },
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "price_missing"

    product = make_product(
        shop,
        owner,
        "Shakar",
        retail="10000.00",
        wholesale="9000.00",
        stock="20.000",
        tiers=[(3, "8500.00")],
    )

    at_tier = _post_sale(
        client,
        {
            "operation_id": str(uuid4()),
            "items": [{"product_id": str(product.id), "quantity": "3.000", "pricing_mode": "tier"}],
            "payments": [{"method": "cash", "amount": "25500.00"}],
        },
    )
    assert at_tier.status_code == 201
    tier_item = at_tier.json()["data"]["items"][0]
    assert tier_item["pricing_mode"] == "tier"
    assert tier_item["unit_price"] == "8500.00"

    below_tier = _post_sale(
        client,
        {
            "operation_id": str(uuid4()),
            "items": [{"product_id": str(product.id), "quantity": "2.000", "pricing_mode": "tier"}],
            "payments": [{"method": "cash", "amount": "18000.00"}],
        },
    )
    assert below_tier.status_code == 201
    fallback_item = below_tier.json()["data"]["items"][0]
    assert fallback_item["pricing_mode"] == "wholesale"
    assert fallback_item["unit_price"] == "9000.00"

    custom = _post_sale(
        client,
        {
            "operation_id": str(uuid4()),
            "items": [
                {
                    "product_id": str(product.id),
                    "quantity": "1.000",
                    "pricing_mode": "custom",
                    "custom_price": "7777.77",
                }
            ],
            "payments": [{"method": "cash", "amount": "7777.77"}],
        },
    )
    assert custom.status_code == 201
    custom_item = custom.json()["data"]["items"][0]
    assert custom_item["pricing_mode"] == "custom"
    assert custom_item["unit_price"] == "7777.77"


def test_custom_price_and_archived_records_are_permission_gated() -> None:
    owner, shop = make_tenant("Baraka")
    product = make_product(shop, owner, "Shakar", retail="10000.00", stock="10.000")
    cashier = make_user(first_name="Kassir")
    make_membership(shop=shop, user=cashier, role=Role.CASHIER)
    cashier_client = _client(cashier)

    custom_payload = {
        "operation_id": str(uuid4()),
        "items": [
            {
                "product_id": str(product.id),
                "quantity": "1.000",
                "pricing_mode": "custom",
                "custom_price": "7000.00",
            }
        ],
        "payments": [{"method": "cash", "amount": "7000.00"}],
    }
    denied = _post_sale(cashier_client, custom_payload)
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "permission_denied"

    client = _client(owner)
    archived_customer = create_customer(shop, owner, name="Arxiv", phone="901112233")
    archived_customer.is_archived = True
    archived_customer.save(update_fields=["is_archived", "updated_at"])
    archived_customer_response = _post_sale(
        client,
        {
            "operation_id": str(uuid4()),
            "customer_id": str(archived_customer.pk),
            "items": [
                {"product_id": str(product.id), "quantity": "1.000", "pricing_mode": "retail"}
            ],
        },
    )
    assert archived_customer_response.status_code == 422
    assert archived_customer_response.json()["error"]["code"] == "validation_error"

    product.is_archived = True
    product.save(update_fields=["is_archived", "updated_at"])
    archived_product_response = _post_sale(
        client,
        {
            "operation_id": str(uuid4()),
            "items": [
                {"product_id": str(product.id), "quantity": "1.000", "pricing_mode": "retail"}
            ],
            "payments": [{"method": "cash", "amount": "10000.00"}],
        },
    )
    assert archived_product_response.status_code == 422
    assert archived_product_response.json()["error"]["code"] == "validation_error"


def test_cross_tenant_sales_and_payments_return_404_or_empty() -> None:
    owner_a, shop_a = make_tenant("A")
    customer_a = create_customer(shop_a, owner_a, name="Aziz", phone="901234567")
    product_a = make_product(shop_a, owner_a, "Shakar", retail="10000.00", stock="10.000")
    sale_a, _ = create_sale(
        shop_a,
        owner_a,
        operation_id=uuid4(),
        customer_id=customer_a.pk,
        items=[line(product_a, "2")],
        payments=[{"method": "cash", "amount": Decimal("5000.00")}],
    )
    payment_a = sale_a.payments.get()

    owner_b, shop_b = make_tenant("B")
    product_b = make_product(shop_b, owner_b, "Tuz", retail="5000.00", stock="10.000")
    client_b = _client(owner_b)

    assert client_b.get("/api/v1/sales").json()["data"] == []
    assert client_b.get("/api/v1/payments").json()["data"] == []
    assert client_b.get(f"/api/v1/sales?customer_id={customer_a.pk}").json()["data"] == []
    assert client_b.get(f"/api/v1/payments?customer_id={customer_a.pk}").json()["data"] == []

    for path in (
        f"/api/v1/sales/{sale_a.pk}",
        f"/api/v1/sales/{sale_a.pk}/receipt",
        f"/api/v1/customers/{customer_a.pk}",
        f"/api/v1/customers/{customer_a.pk}/balance",
        f"/api/v1/customers/{customer_a.pk}/sales",
        f"/api/v1/customers/{customer_a.pk}/payments",
    ):
        response = client_b.get(path)
        assert response.status_code == 404, path
        assert response.json()["error"]["code"] == "not_found"

    pay_response = _post_payment(
        client_b,
        sale_a.pk,
        {"operation_id": str(uuid4()), "method": "cash", "amount": "1000.00"},
    )
    assert pay_response.status_code == 404
    assert pay_response.json()["error"]["code"] == "not_found"

    reverse_response = client_b.post(
        f"/api/v1/payments/{payment_a.pk}/reverse",
        {"reason": "Xato"},
        format="json",
    )
    assert reverse_response.status_code == 404
    assert reverse_response.json()["error"]["code"] == "not_found"

    foreign_customer_sale = _post_sale(
        client_b,
        {
            "operation_id": str(uuid4()),
            "customer_id": str(customer_a.pk),
            "items": [
                {"product_id": str(product_b.id), "quantity": "1.000", "pricing_mode": "retail"}
            ],
        },
    )
    assert foreign_customer_sale.status_code == 404
    assert foreign_customer_sale.json()["error"]["code"] == "not_found"

    foreign_product_sale = _post_sale(
        client_b,
        {
            "operation_id": str(uuid4()),
            "items": [
                {"product_id": str(product_a.id), "quantity": "1.000", "pricing_mode": "retail"}
            ],
            "payments": [{"method": "cash", "amount": "10000.00"}],
        },
    )
    assert foreign_product_sale.status_code == 404
    assert foreign_product_sale.json()["error"]["code"] == "not_found"

    # Shop A is untouched.
    assert Sale.objects.filter(shop=shop_b).count() == 0
    refreshed_a = get_sale(shop_a, sale_a.pk)
    assert Payment.objects.filter(sale=refreshed_a).count() == 1
    assert refreshed_a.paid_amount == Decimal("5000.00")


def test_list_filters_by_tashkent_date_range() -> None:
    owner, shop = make_tenant("Baraka")
    product = make_product(shop, owner, "Shakar", retail="10000.00", stock="10.000")
    create_sale(
        shop,
        owner,
        operation_id=uuid4(),
        items=[line(product, "1")],
        payments=[{"method": "cash", "amount": Decimal("10000.00")}],
    )
    client = _client(owner)
    today = timezone.localtime(timezone.now()).date()
    yesterday = today - timedelta(days=1)

    assert len(client.get(f"/api/v1/sales?from={today}&to={today}").json()["data"]) == 1
    assert client.get(f"/api/v1/sales?from={yesterday}&to={yesterday}").json()["data"] == []
    assert len(client.get(f"/api/v1/payments?from={today}&to={today}").json()["data"]) == 1
    assert client.get(f"/api/v1/payments?from={yesterday}&to={yesterday}").json()["data"] == []
    assert client.get("/api/v1/sales?from=not-a-date").status_code == 422
    assert client.get("/api/v1/payments?method=cheque").status_code == 422


def test_median_sale_round_trip_is_under_400ms() -> None:
    """M4 exit criterion: median online sale round-trip < 400 ms."""
    owner, shop = make_tenant("Baraka")
    product = make_product(shop, owner, "Shakar", retail="10000.00", stock="100.000")
    client = _client(owner)
    durations: list[float] = []
    sale_ids: set[str] = set()
    for _ in range(9):
        operation_id = uuid4()
        payload = {
            "operation_id": str(operation_id),
            "items": [
                {"product_id": str(product.id), "quantity": "1.000", "pricing_mode": "retail"}
            ],
            "payments": [{"method": "cash", "amount": "10000.00"}],
        }
        started = time.perf_counter()
        response = _post_sale(client, payload)
        durations.append(time.perf_counter() - started)
        assert response.status_code == 201, response.json()
        sale_ids.add(response.json()["data"]["id"])

    assert len(sale_ids) == 9
    median = sorted(durations)[len(durations) // 2]
    assert median < 0.4, f"median round-trip {median * 1000:.1f} ms"
    assert StockBalance.objects.get(shop=shop, product=product).quantity == Decimal("91.000")


def test_direct_service_payment_reflects_in_api_detail() -> None:
    owner, shop = make_tenant("Baraka")
    product = make_product(shop, owner, "Shakar", retail="10000.00", stock="10.000")
    customer = create_customer(shop, owner, name="Aziz", phone="901234567")
    sale, _ = create_sale(
        shop,
        owner,
        operation_id=uuid4(),
        customer_id=customer.pk,
        items=[line(product, "3")],
    )
    add_payment(
        shop,
        owner,
        sale.pk,
        operation_id=uuid4(),
        method="card",
        amount=Decimal("5000.00"),
    )
    client = _client(owner)
    data = client.get(f"/api/v1/sales/{sale.pk}").json()["data"]
    assert data["total_amount"] == "30000.00"
    assert data["paid_amount"] == "5000.00"
    assert data["outstanding"] == "25000.00"
    assert data["payments"][0]["method"] == "card"
