"""Catalog API tests for tenant-scoped variants and footwear pack templates."""

from typing import Any
from uuid import uuid4

import pytest
from rest_framework.test import APIClient

from accounts.models import User
from catalog.models import PackTemplate
from shops.models import Shop
from shops.services.create_shop import create_shop_with_owner
from tests.factories import make_user

pytestmark = pytest.mark.django_db


def _tenant() -> tuple[User, Shop, APIClient]:
    owner = make_user()
    shop = create_shop_with_owner(owner=owner, name="Footwear test shop")
    client = APIClient()
    client.force_authenticate(user=owner)
    return owner, shop, client


def _product(client: APIClient, **values: Any) -> dict[str, Any]:
    response = client.post(
        "/api/v1/products",
        {"name": "Sport Runner", **values},
        format="json",
    )
    assert response.status_code == 201, response.json()
    return response.json()["data"]


def test_variants_and_multiple_pack_templates_crud() -> None:
    _owner, _shop, client = _tenant()
    product = _product(client)

    black = client.post(
        f"/api/v1/products/{product['id']}/variants",
        {"color": "Black", "sku": "RUN-BLK", "barcode": "4780000000991"},
        format="json",
    )
    assert black.status_code == 201, black.json()
    variant_id = black.json()["data"]["id"]
    assert black.json()["data"]["color"] == "Black"

    second_variant = client.post(
        f"/api/v1/products/{product['id']}/variants",
        {"color": "White", "sku": "RUN-WHT"},
        format="json",
    )
    assert second_variant.status_code == 201, second_variant.json()
    assert [
        row["color"]
        for row in client.get(f"/api/v1/products/{product['id']}/variants").json()["data"]
    ] == ["Black", "White"]

    payload = {
        "name": "Supplier A",
        "composition": [
            {"size": 38, "pairs": 2},
            {"size": 36, "pairs": 1},
            {"size": 37, "pairs": 3},
        ],
    }
    first = client.post(
        f"/api/v1/variants/{variant_id}/pack-templates",
        payload,
        format="json",
    )
    assert first.status_code == 201, first.json()
    template_id = first.json()["data"]["id"]
    assert first.json()["data"]["composition"] == [
        {"size": 36, "pairs": 1},
        {"size": 37, "pairs": 3},
        {"size": 38, "pairs": 2},
    ]
    assert first.json()["data"]["is_locked"] is False

    second = client.post(
        f"/api/v1/variants/{variant_id}/pack-templates",
        {
            "name": "Supplier B",
            "composition": [{"size": 37, "pairs": 1}, {"size": 38, "pairs": 1}],
        },
        format="json",
    )
    assert second.status_code == 201, second.json()
    assert len(client.get(f"/api/v1/variants/{variant_id}/pack-templates").json()["data"]) == 2

    updated = client.patch(
        f"/api/v1/pack-templates/{template_id}",
        {
            "name": "Supplier A revised",
            "composition": [{"size": 39, "pairs": 2}],
        },
        format="json",
    )
    assert updated.status_code == 200, updated.json()
    assert updated.json()["data"]["composition"] == [{"size": 39, "pairs": 2}]


def test_variant_identity_is_unique_and_tenant_scoped() -> None:
    _owner, _shop, client = _tenant()
    product = _product(client, sku="LEGACY-SKU")

    duplicate_legacy_sku = client.post(
        f"/api/v1/products/{product['id']}/variants",
        {"color": "Black", "sku": "LEGACY-SKU"},
        format="json",
    )
    assert duplicate_legacy_sku.status_code == 409

    created = client.post(
        f"/api/v1/products/{product['id']}/variants",
        {"color": "Black", "sku": "RUN-BLK"},
        format="json",
    )
    assert created.status_code == 201
    duplicate_color = client.post(
        f"/api/v1/products/{product['id']}/variants",
        {"color": "black", "sku": "RUN-BLK-2"},
        format="json",
    )
    assert duplicate_color.status_code == 409

    other_owner = make_user()
    other_shop = create_shop_with_owner(owner=other_owner, name="Other shop")
    other_client = APIClient()
    other_client.force_authenticate(user=other_owner)
    assert other_client.get(f"/api/v1/products/{product['id']}/variants").status_code == 404
    assert other_shop.id != _shop.id


def test_pack_composition_validation_and_locked_template() -> None:
    _owner, _shop, client = _tenant()
    product = _product(client)
    variant = client.post(
        f"/api/v1/products/{product['id']}/variants",
        {"color": "Black"},
        format="json",
    ).json()["data"]
    path = f"/api/v1/variants/{variant['id']}/pack-templates"

    invalid = client.post(
        path,
        {
            "name": "Duplicate sizes",
            "composition": [{"size": 36, "pairs": 1}, {"size": 36, "pairs": 2}],
        },
        format="json",
    )
    assert invalid.status_code == 422

    created = client.post(
        path,
        {
            "name": "Six-size pack",
            "composition": [{"size": 36, "pairs": 1}, {"size": 37, "pairs": 1}],
        },
        format="json",
    )
    assert created.status_code == 201
    template_id = created.json()["data"]["id"]
    PackTemplate.objects.filter(pk=template_id).update(is_locked=True)

    update = client.patch(
        f"/api/v1/pack-templates/{template_id}",
        {"name": "Changed", "composition": [{"size": 38, "pairs": 2}]},
        format="json",
    )
    assert update.status_code == 409
    assert update.json()["error"]["code"] == "pack_template_locked"
    assert client.delete(f"/api/v1/pack-templates/{template_id}").status_code == 409


def test_variant_pack_flows_through_purchase_and_sale_apis() -> None:
    _owner, _shop, client = _tenant()
    product = _product(
        client,
        cost_price="50.00",
        retail_price="100.00",
        pack_size=6,
    )
    variant = client.post(
        f"/api/v1/products/{product['id']}/variants",
        {"color": "Black"},
        format="json",
    ).json()["data"]
    template = client.post(
        f"/api/v1/variants/{variant['id']}/pack-templates",
        {
            "name": "Five-pair",
            "composition": [{"size": 36, "pairs": 2}, {"size": 37, "pairs": 3}],
        },
        format="json",
    ).json()["data"]

    purchase = client.post(
        "/api/v1/purchases",
        {
            "items": [
                {
                    "product_id": product["id"],
                    "variant_id": variant["id"],
                    "pack_template_id": template["id"],
                    "quantity": "2",
                    "unit_cost": "50.00",
                }
            ]
        },
        format="json",
    )
    assert purchase.status_code == 201, purchase.json()
    purchased_item = purchase.json()["data"]["items"][0]
    assert purchased_item["variant"]["color"] == "Black"
    assert purchased_item["pack_template"]["name"] == "Five-pair"
    assert purchased_item["pack_size"] == 5
    assert purchased_item["composition_snapshot"] == [
        {"size": 36, "pairs": 2},
        {"size": 37, "pairs": 3},
    ]

    operation_id = str(uuid4())
    sale = client.post(
        "/api/v1/sales",
        {
            "operation_id": operation_id,
            "items": [
                {
                    "product_id": product["id"],
                    "variant_id": variant["id"],
                    "pack_template_id": template["id"],
                    "quantity": "1",
                    "pricing_mode": "retail",
                }
            ],
            "payments": [{"method": "cash", "amount": "100.00"}],
        },
        format="json",
        HTTP_IDEMPOTENCY_KEY=operation_id,
    )
    assert sale.status_code == 201, sale.json()
    sold_item = sale.json()["data"]["items"][0]
    assert sold_item["variant"]["color"] == "Black"
    assert sold_item["pack_template"]["name"] == "Five-pair"
    assert sold_item["composition_snapshot"] == purchased_item["composition_snapshot"]

    stock_rows = client.get("/api/v1/stock").json()["data"]
    assert len(stock_rows) == 2
    variant_stock = next(row for row in stock_rows if row["variant"] is not None)
    legacy_stock = next(row for row in stock_rows if row["variant"] is None)
    assert variant_stock["quantity"] == "1.000"
    assert legacy_stock["quantity"] == "0.000"
