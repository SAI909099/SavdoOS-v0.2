"""Analytics and Excel export: metric correctness, filters, pagination, tenancy."""

import json
from datetime import timedelta
from decimal import Decimal
from io import BytesIO
from uuid import uuid4

import pytest
from django.utils import timezone
from openpyxl import load_workbook
from rest_framework.test import APIClient

from accounts.models import User
from analytics.views import XLSX_CONTENT_TYPE
from catalog.models import Product
from customers.services import create_customer
from inventory.models import PurchasePayment
from sales.models import Sale
from sales.services import add_payment, create_sale
from shops.models import Shop
from tests.helpers_sales import line, make_product, make_tenant

pytestmark = pytest.mark.django_db


def _client(user: User) -> APIClient:
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def test_analytics_endpoints_require_authentication() -> None:
    client = APIClient()
    for path in (
        "/api/v1/analytics/summary",
        "/api/v1/analytics/debts",
        "/api/v1/analytics/top-products",
        "/api/v1/analytics/sales",
        "/api/v1/analytics/stock-value",
        "/api/v1/analytics/export.xlsx",
    ):
        response = client.get(path)
        assert response.status_code == 401, path
        assert response.json()["error"]["code"] == "auth_required"

    export_response = client.get(
        "/api/v1/analytics/export.xlsx",
        HTTP_ACCEPT=XLSX_CONTENT_TYPE,
    )
    assert export_response.status_code == 401
    assert json.loads(export_response.content)["error"]["code"] == "auth_required"


def _seed_report() -> tuple[User, Shop, APIClient, Product, Product, Sale, Sale]:
    owner, shop = make_tenant("Baraka")
    client = _client(owner)
    first_product = make_product(
        shop,
        owner,
        "Shakar",
        cost="1000.00",
        retail="1500.00",
        stock="20.000",
    )
    second_product = make_product(
        shop,
        owner,
        "Tuz",
        cost="500.00",
        retail="2000.00",
        stock="20.000",
    )
    customer = create_customer(shop, owner, name="Aziz Karimov", phone="901234567")

    first_sale, _ = create_sale(
        shop,
        owner,
        operation_id=uuid4(),
        customer_id=customer.pk,
        items=[line(first_product, "4")],
        payments=[
            {"method": "cash", "amount": Decimal("2000.00")},
            {"method": "card", "amount": Decimal("1000.00")},
        ],
    )
    second_sale, _ = create_sale(
        shop,
        owner,
        operation_id=uuid4(),
        items=[line(first_product, "2"), line(second_product, "1")],
        payments=[
            {"method": "cash", "amount": Decimal("1000.00")},
            {"method": "card", "amount": Decimal("4000.00")},
        ],
    )
    add_payment(
        shop,
        owner,
        first_sale.pk,
        operation_id=uuid4(),
        method="cash",
        amount=Decimal("1000.00"),
    )
    return owner, shop, client, first_product, second_product, first_sale, second_sale


def test_summary_top_products_and_sales_report() -> None:
    owner, shop, client, first_product, second_product, first_sale, _second_sale = _seed_report()

    summary = client.get("/api/v1/analytics/summary")
    assert summary.status_code == 200
    data = summary.json()["data"]
    metrics = data["metrics"]
    assert metrics["sales_count"] == 2
    assert metrics["customers_count"] == 1
    assert metrics["revenue_gross"] == "11000.00"
    assert metrics["refunds"] == "0.00"
    assert metrics["revenue_net"] == "11000.00"
    assert metrics["cogs"] == "6500.00"
    assert metrics["gross_profit"] == "4500.00"
    assert metrics["cost_coverage_pct"] == "100.0"
    assert metrics["cash_received"] == "4000.00"
    assert metrics["card_received"] == "5000.00"
    assert metrics["cash_in_total"] == "9000.00"
    assert metrics["supplier_paid_total"] == "30000.00"
    assert metrics["net_cashflow"] == "-21000.00"
    assert metrics["receivables_current"] == "2000.00"
    assert metrics["payables_current"] == "0.00"
    assert metrics["avg_sale_value"] == "5500.00"
    assert metrics["stock_value_cost"] == "23500.00"
    assert metrics["stock_value_retail"] == "59000.00"
    assert metrics["low_stock_count"] == 0
    assert data["daily"] == [
        {
            "date": timezone.localdate().isoformat(),
            "sales_count": 2,
            "revenue": "11000.00",
        }
    ]

    top = client.get("/api/v1/analytics/top-products?sort=quantity")
    assert top.status_code == 200
    products = top.json()["data"]
    assert [row["product_id"] for row in products] == [
        str(first_product.id),
        str(second_product.id),
    ]
    assert products[0] == {
        "product_id": str(first_product.id),
        "product_name": "Shakar",
        "quantity_sold": "6.000",
        "pairs_sold": "6.000",
        "sales_count": 2,
        "revenue": "9000.00",
        "cogs": "6000.00",
        "gross_profit": "3000.00",
    }
    assert products[1]["quantity_sold"] == "1.000"
    assert products[1]["revenue"] == "2000.00"
    assert products[1]["gross_profit"] == "1500.00"
    assert client.get("/api/v1/analytics/top-products?sort=bad").status_code == 422
    assert client.get("/api/v1/analytics/top-products?limit=0").status_code == 422

    stock_value = client.get("/api/v1/analytics/stock-value").json()["data"]
    assert stock_value == {
        "stock_value_cost": "23500.00",
        "stock_value_retail": "59000.00",
        "low_stock_count": 0,
    }

    report = client.get("/api/v1/analytics/sales?limit=1")
    assert report.status_code == 200
    first_page = report.json()
    assert len(first_page["data"]) == 1
    assert first_page["page"]["has_more"] is True
    next_page = client.get(
        f"/api/v1/analytics/sales?limit=1&cursor={first_page['page']['next_cursor']}"
    ).json()
    assert len(next_page["data"]) == 1
    assert next_page["page"]["has_more"] is False
    rows = {row["id"]: row for row in first_page["data"] + next_page["data"]}
    first_row = rows[str(first_sale.id)]
    assert first_row["customer_name"] == "Aziz Karimov"
    assert first_row["total_amount"] == "6000.00"
    assert first_row["paid_amount"] == "4000.00"
    assert first_row["outstanding"] == "2000.00"
    assert first_row["cogs"] == "4000.00"
    assert first_row["gross_profit"] == "2000.00"
    assert first_row["items"] == [
        {
            "product_name": "Shakar",
            "variant_color": None,
            "pack_template_name": None,
            "composition_snapshot": [],
            "quantity": "4.000",
            "line_total": "6000.00",
        }
    ]

    today = timezone.localdate().isoformat()
    old_sale, _ = create_sale(
        shop,
        owner,
        operation_id=uuid4(),
        items=[line(first_product, "1")],
        payments=[{"method": "cash", "amount": Decimal("1500.00")}],
    )
    Sale.objects.filter(pk=old_sale.pk).update(created_at=timezone.now() - timedelta(days=2))

    filtered = client.get(f"/api/v1/analytics/summary?from={today}&to={today}").json()["data"]
    assert filtered["metrics"]["sales_count"] == 2
    assert filtered["metrics"]["revenue_net"] == "11000.00"
    all_time = client.get("/api/v1/analytics/summary").json()["data"]
    assert all_time["metrics"]["sales_count"] == 3
    assert all_time["metrics"]["revenue_net"] == "12500.00"


def test_excel_export_contains_summary_sales_products_and_daily_sheets() -> None:
    _owner, _shop, client, first_product, _second_product, _first_sale, _second_sale = (
        _seed_report()
    )
    today = timezone.localdate().isoformat()
    response = client.get(
        f"/api/v1/analytics/export.xlsx?from={today}&to={today}",
        HTTP_ACCEPT="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )

    assert response.status_code == 200
    assert response["Content-Type"] == (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    assert "savdoos-hisobot-" in response["Content-Disposition"]
    workbook = load_workbook(BytesIO(response.content), data_only=True)
    assert workbook.sheetnames == ["Xulosa", "Sotuvlar", "Mahsulotlar", "Kunlik"]

    overview = list(workbook["Xulosa"].iter_rows(values_only=True))
    metric_map = {row[0]: row[1] for row in overview if row and row[0]}
    assert metric_map["Sotuvlar soni"] == 2
    assert metric_map["Sof savdo tushumi"] == 11000
    assert metric_map["Yalpi foyda"] == 4500
    assert metric_map["Mijozlardan jami kirim"] == 9000
    assert metric_map["Yetkazib beruvchilarga to'lovlar"] == 30000
    assert metric_map["Sof pul oqimi"] == -21000
    assert metric_map["Joriy qarzdorlik"] == 2000
    assert metric_map["Yetkazib beruvchilarga qarz"] == 0

    sales_rows = list(workbook["Sotuvlar"].iter_rows(values_only=True))
    assert len(sales_rows) == 3
    assert sales_rows[1][1].startswith("S-")
    assert sales_rows[1][2] in {"Chakana mijoz", "Aziz Karimov"}

    product_rows = list(workbook["Mahsulotlar"].iter_rows(values_only=True))
    assert len(product_rows) == 3
    assert product_rows[1][1] == "Shakar"
    assert product_rows[1][2] == 6
    assert product_rows[1][4] == 9000
    assert product_rows[2][1] == "Tuz"
    assert product_rows[2][2] == 1

    daily_rows = list(workbook["Kunlik"].iter_rows(values_only=True))
    assert daily_rows == [
        ("Sana", "Sotuvlar soni", "Savdo tushumi"),
        (today, 2, 11000),
    ]
    assert first_product.name == "Shakar"


def test_debt_overview_lists_customer_receivables_and_supplier_payables() -> None:
    _owner, _shop, client, first_product, _second_product, _first_sale, _second_sale = (
        _seed_report()
    )
    supplier = client.post("/api/v1/suppliers", {"name": "Oloy"}, format="json").json()["data"]
    purchase_response = client.post(
        "/api/v1/purchases",
        {
            "supplier_id": supplier["id"],
            "paid_amount": "2500.00",
            "payment_method": "transfer",
            "items": [
                {
                    "product_id": str(first_product.id),
                    "quantity": "3",
                    "unit_cost": "2000.00",
                }
            ],
        },
        format="json",
    )
    assert purchase_response.status_code == 201, purchase_response.json()
    purchase = purchase_response.json()["data"]

    summary = client.get("/api/v1/analytics/summary").json()["data"]["metrics"]
    assert summary["receivables_current"] == "2000.00"
    assert summary["payables_current"] == "3500.00"

    overview = client.get("/api/v1/analytics/debts")
    assert overview.status_code == 200
    data = overview.json()["data"]
    assert data["receivables_total"] == "2000.00"
    assert data["payables_total"] == "3500.00"
    assert data["receivables"] == [
        {
            "customer_id": data["receivables"][0]["customer_id"],
            "name": "Aziz Karimov",
            "phone": "+998901234567",
            "sales_count": 1,
            "outstanding": "2000.00",
            "is_archived": False,
        }
    ]
    assert data["payables"] == [
        {
            "supplier_id": supplier["id"],
            "name": "Oloy",
            "phone": "",
            "purchases_count": 1,
            "total_purchases": "6000.00",
            "paid_amount": "2500.00",
            "outstanding": "3500.00",
        }
    ]

    operation_id = str(uuid4())
    payment = client.post(
        f"/api/v1/purchases/{purchase['id']}/payments",
        {"operation_id": operation_id, "method": "cash", "amount": "1500.00"},
        format="json",
        HTTP_IDEMPOTENCY_KEY=operation_id,
    )
    assert payment.status_code == 201, payment.json()
    updated = client.get("/api/v1/analytics/debts").json()["data"]
    assert updated["payables_total"] == "2000.00"
    assert updated["payables"][0]["paid_amount"] == "4000.00"
    assert updated["payables"][0]["outstanding"] == "2000.00"
    assert (
        client.get("/api/v1/analytics/summary").json()["data"]["metrics"]["payables_current"]
        == "2000.00"
    )


def test_cashflow_counts_todays_debt_collection_and_supplier_payments() -> None:
    owner, shop, client, first_product, _second_product, _first_sale, _second_sale = _seed_report()
    customer = create_customer(
        shop,
        owner,
        name="Qarz Mijoz",
        phone="901112233",
    )
    credit_sale, _ = create_sale(
        shop,
        owner,
        operation_id=uuid4(),
        customer_id=customer.pk,
        items=[line(first_product, "1")],
        payments=[],
    )
    Sale.objects.filter(pk=credit_sale.pk).update(created_at=timezone.now() - timedelta(days=2))
    add_payment(
        shop,
        owner,
        credit_sale.pk,
        operation_id=uuid4(),
        method="cash",
        amount=Decimal("700.00"),
    )

    supplier = client.post("/api/v1/suppliers", {"name": "Oloy"}, format="json").json()["data"]
    purchase_response = client.post(
        "/api/v1/purchases",
        {
            "supplier_id": supplier["id"],
            "paid_amount": "2500.00",
            "payment_method": "transfer",
            "items": [
                {
                    "product_id": str(first_product.id),
                    "quantity": "3",
                    "unit_cost": "2000.00",
                }
            ],
        },
        format="json",
    )
    assert purchase_response.status_code == 201, purchase_response.json()
    purchase = purchase_response.json()["data"]
    operation_id = str(uuid4())
    installment = client.post(
        f"/api/v1/purchases/{purchase['id']}/payments",
        {"operation_id": operation_id, "method": "cash", "amount": "1500.00"},
        format="json",
        HTTP_IDEMPOTENCY_KEY=operation_id,
    )
    assert installment.status_code == 201, installment.json()

    old_purchase_response = client.post(
        "/api/v1/purchases",
        {
            "supplier_id": supplier["id"],
            "paid_amount": "1000.00",
            "payment_method": "cash",
            "items": [
                {
                    "product_id": str(first_product.id),
                    "quantity": "1",
                    "unit_cost": "1000.00",
                }
            ],
        },
        format="json",
    )
    old_purchase = old_purchase_response.json()["data"]
    PurchasePayment.objects.filter(purchase_id=old_purchase["id"]).update(
        paid_at=timezone.now() - timedelta(days=1)
    )

    today = timezone.localdate().isoformat()
    metrics = client.get(f"/api/v1/analytics/summary?from={today}&to={today}").json()["data"][
        "metrics"
    ]
    assert metrics["sales_count"] == 2
    assert metrics["revenue_net"] == "11000.00"
    assert metrics["cash_received"] == "4700.00"
    assert metrics["card_received"] == "5000.00"
    assert metrics["cash_in_total"] == "9700.00"
    assert metrics["supplier_paid_total"] == "34000.00"
    assert metrics["net_cashflow"] == "-24300.00"

    all_time = client.get("/api/v1/analytics/summary").json()["data"]["metrics"]
    assert all_time["supplier_paid_total"] == "35000.00"
    assert all_time["net_cashflow"] == "-25300.00"


def test_analytics_are_scoped_to_the_current_shop() -> None:
    _owner, _shop, seeded_client, _first, _second, _first_sale, _second_sale = _seed_report()
    assert (
        seeded_client.get("/api/v1/analytics/summary").json()["data"]["metrics"]["sales_count"] == 2
    )
    other_owner, _other_shop = make_tenant("Boshqa do'kon")
    other = _client(other_owner)

    summary = other.get("/api/v1/analytics/summary").json()["data"]
    assert summary["metrics"]["sales_count"] == 0
    assert summary["metrics"]["revenue_net"] == "0.00"
    assert summary["metrics"]["receivables_current"] == "0.00"
    assert summary["metrics"]["payables_current"] == "0.00"
    assert summary["metrics"]["cash_in_total"] == "0.00"
    assert summary["metrics"]["supplier_paid_total"] == "0.00"
    assert summary["metrics"]["net_cashflow"] == "0.00"
    assert summary["daily"] == []
    debts = other.get("/api/v1/analytics/debts").json()["data"]
    assert debts == {
        "receivables_total": "0.00",
        "payables_total": "0.00",
        "receivables": [],
        "payables": [],
    }
    assert other.get("/api/v1/analytics/top-products").json()["data"] == []
    assert other.get("/api/v1/analytics/sales").json()["data"] == []
