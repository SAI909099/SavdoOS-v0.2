"""Catalog REST API: CRUD, filters, tiers, image upload, auth and tenancy."""

import io
from collections.abc import Iterator
from decimal import Decimal
from typing import Any, cast
from urllib.parse import urlsplit

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.http import StreamingHttpResponse
from PIL import Image
from rest_framework.test import APIClient

from accounts.models import User
from catalog.models import Category, Product, ProductPriceTier, Supplier
from inventory.models import StockBalance, StockMovement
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


def _png(name: str = "rasm.png") -> SimpleUploadedFile:
    buffer = io.BytesIO()
    Image.new("RGB", (8, 8), color=(200, 50, 50)).save(buffer, format="PNG")
    return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/png")


def _create_product_via_api(client: APIClient, **overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "name": "Shakar 1kg",
        "sku": "SH-001",
        "barcode": "4780000000011",
        "cost_price": "9000.00",
        "retail_price": "12000.00",
        "wholesale_price": "11000.00",
        "min_stock": "5.000",
    }
    payload.update(overrides)
    response = client.post("/api/v1/products", payload, format="json")
    assert response.status_code == 201, response.json()
    return response.json()["data"]


def test_catalog_endpoints_require_authentication() -> None:
    client = APIClient()
    for path in ("/api/v1/categories", "/api/v1/products", "/api/v1/suppliers"):
        response = client.get(path)
        assert response.status_code == 401
        error = response.json()["error"]
        assert error["code"] == "auth_required"
        assert set(error) >= {"code", "message", "details", "request_id"}


def test_units_api_is_removed() -> None:
    owner, _ = _tenant()
    client = _client(owner)

    assert client.get("/api/v1/units").status_code == 404
    assert client.post("/api/v1/units", {"name": "Paket"}, format="json").status_code == 404


def test_categories_and_suppliers_api() -> None:
    owner, _ = _tenant()
    client = _client(owner)

    created_category = client.post("/api/v1/categories", {"name": "Oziq-ovqat"}, format="json")
    assert created_category.status_code == 201
    category_id = created_category.json()["data"]["id"]
    assert client.get("/api/v1/categories").json()["data"] == [
        {"id": category_id, "name": "Oziq-ovqat"}
    ]
    assert (
        client.patch(
            f"/api/v1/categories/{category_id}", {"name": "Ichimliklar"}, format="json"
        ).json()["data"]["name"]
        == "Ichimliklar"
    )
    assert (
        client.post("/api/v1/categories", {"name": "ichimliklar"}, format="json").status_code == 409
    )

    created_supplier = client.post(
        "/api/v1/suppliers",
        {"name": "Oloy bozori", "phone": "+998901112233"},
        format="json",
    )
    assert created_supplier.status_code == 201
    supplier_id = created_supplier.json()["data"]["id"]
    assert client.get(f"/api/v1/suppliers/{supplier_id}").json()["data"]["phone"] == "+998901112233"
    assert (
        client.patch(f"/api/v1/suppliers/{supplier_id}", {"phone": "123"}, format="json").json()[
            "data"
        ]["phone"]
        == "123"
    )
    assert client.get("/api/v1/suppliers").json()["data"][0]["name"] == "Oloy bozori"

    # Category in use cannot be deleted.
    _create_product_via_api(client, category_id=category_id)
    conflict = client.delete(f"/api/v1/categories/{category_id}")
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "category_in_use"


def test_products_api_crud_filters_tiers_and_archive() -> None:
    owner, _ = _tenant()
    client = _client(owner)

    food = client.post("/api/v1/categories", {"name": "Oziq-ovqat"}, format="json").json()["data"]
    drinks = client.post("/api/v1/categories", {"name": "Ichimliklar"}, format="json").json()[
        "data"
    ]

    product = _create_product_via_api(client, category_id=food["id"])
    cola = _create_product_via_api(
        client,
        name="Coca-Cola 1.5L",
        sku="CC-15",
        barcode="4780000001015",
        category_id=drinks["id"],
        retail_price="14000.00",
    )

    assert product["category"]["name"] == "Oziq-ovqat"
    assert "unit" not in product
    assert "unit_id" not in product
    assert product["cost_price"] == "9000.00"
    assert product["wholesale_price"] == "11000.00"
    assert product["image"] is None
    assert product["price_tiers"] == []

    duplicate = client.post(
        "/api/v1/products",
        {"name": "Boshqa", "barcode": "4780000000011"},
        format="json",
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "barcode_already_exists"

    detail = client.get(f"/api/v1/products/{product['id']}").json()["data"]
    assert detail["name"] == "Shakar 1kg"

    patched = client.patch(
        f"/api/v1/products/{product['id']}",
        {"retail_price": "13500.00", "min_stock": "7.000"},
        format="json",
    )
    assert patched.status_code == 200
    assert patched.json()["data"]["retail_price"] == "13500.00"
    assert patched.json()["data"]["min_stock"] == "7.000"

    # Filter by q, barcode, category.
    assert [p["name"] for p in client.get("/api/v1/products?q=cola").json()["data"]] == [
        "Coca-Cola 1.5L"
    ]
    assert [p["name"] for p in client.get("/api/v1/products?q=CC-15").json()["data"]] == [
        "Coca-Cola 1.5L"
    ]
    assert [
        p["name"] for p in client.get("/api/v1/products?barcode=4780000001015").json()["data"]
    ] == ["Coca-Cola 1.5L"]
    assert [
        p["name"] for p in client.get(f"/api/v1/products?category_id={food['id']}").json()["data"]
    ] == ["Shakar 1kg"]
    # low_stock: cola has min_stock 5 and zero stock; product has min_stock 7.
    low = client.get("/api/v1/products?low_stock=true").json()["data"]
    assert {p["id"] for p in low} == {product["id"], cola["id"]}
    assert client.get("/api/v1/products?category_id=bad").status_code == 422

    tiers = client.post(
        f"/api/v1/products/{product['id']}/tiers",
        {"min_quantity": 10, "price": "10500.00"},
        format="json",
    )
    assert tiers.status_code == 201
    tier_id = tiers.json()["data"]["id"]
    assert client.get(f"/api/v1/products/{product['id']}/tiers").json()["data"] == [
        {"id": tier_id, "min_quantity": 10, "price": "10500.00"}
    ]
    assert (
        client.post(
            f"/api/v1/products/{product['id']}/tiers",
            {"min_quantity": 10, "price": "10400.00"},
            format="json",
        ).status_code
        == 409
    )
    assert (
        client.post(
            f"/api/v1/products/{product['id']}/tiers",
            {"min_quantity": 1, "price": "10400.00"},
            format="json",
        ).status_code
        == 422
    )
    assert client.delete(f"/api/v1/products/{product['id']}/tiers/{tier_id}").status_code == 204

    archived = client.delete(f"/api/v1/products/{product['id']}")
    assert archived.status_code == 200
    assert archived.json()["data"]["is_archived"] is True
    names = [p["name"] for p in client.get("/api/v1/products").json()["data"]]
    assert names == ["Coca-Cola 1.5L"]
    names_all = [
        p["name"] for p in client.get("/api/v1/products?include_archived=true").json()["data"]
    ]
    assert set(names_all) == {"Coca-Cola 1.5L", "Shakar 1kg"}

    assert (
        client.post(f"/api/v1/products/{product['id']}/unarchive").json()["data"]["is_archived"]
        is False
    )
    assert (
        client.post(f"/api/v1/products/{product['id']}/archive").json()["data"]["is_archived"]
        is True
    )


def test_products_api_pack_size_default_update_and_validation() -> None:
    owner, _ = _tenant()
    client = _client(owner)

    default_product = _create_product_via_api(client)
    assert default_product["pack_size"] == 1
    assert default_product["stock_quantity"] == "0.000"

    product = _create_product_via_api(
        client,
        name="10 donalik shakar",
        sku="SH-010",
        barcode="4780000000100",
        pack_size=10,
    )
    assert product["pack_size"] == 10
    assert client.get(f"/api/v1/products/{product['id']}").json()["data"]["pack_size"] == 10

    patched = client.patch(
        f"/api/v1/products/{product['id']}",
        {"pack_size": 12},
        format="json",
    )
    assert patched.status_code == 200, patched.json()
    assert patched.json()["data"]["pack_size"] == 12

    for invalid in (0, -1, 1.5, "2.5", "abc", None):
        create_error = client.post(
            "/api/v1/products",
            {
                "name": "Yaroqsiz pachka",
                "sku": f"BAD-{invalid}",
                "barcode": f"BC-BAD-{invalid}",
                "pack_size": invalid,
            },
            format="json",
        )
        assert create_error.status_code == 422, (invalid, create_error.json())
        error = create_error.json()["error"]
        assert error["code"] == "invalid_quantity"
        assert error["details"] == {"field": "pack_size"}

        patch_error = client.patch(
            f"/api/v1/products/{product['id']}",
            {"pack_size": invalid},
            format="json",
        )
        assert patch_error.status_code == 422
        assert patch_error.json()["error"]["code"] == "invalid_quantity"
    assert client.get(f"/api/v1/products/{product['id']}").json()["data"]["pack_size"] == 12


def test_products_api_create_with_initial_stock_and_stock_quantity() -> None:
    owner, shop = _tenant()
    client = _client(owner)

    created = _create_product_via_api(
        client,
        name="Boshlang'ich qoldiq",
        sku="INIT-001",
        barcode="4780000000901",
        cost_price="8500.00",
        retail_price="12000.00",
        initial_quantity="12",
    )
    product_id = created["id"]
    assert created["cost_price"] == "8500.00"
    assert created["retail_price"] == "12000.00"
    assert created["stock_quantity"] == "12.000"

    assert client.get(f"/api/v1/products/{product_id}").json()["data"]["stock_quantity"] == "12.000"
    listed = client.get("/api/v1/products").json()["data"]
    assert [row["stock_quantity"] for row in listed if row["id"] == product_id] == ["12.000"]

    stock = client.get("/api/v1/stock?limit=100").json()["data"]
    stock_row = next(row for row in stock if row["product"]["id"] == product_id)
    assert stock_row["quantity"] == "12.000"

    movements = client.get(f"/api/v1/stock/movements?product_id={product_id}").json()["data"]
    assert len(movements) == 1
    movement = movements[0]
    assert movement["movement_type"] == "initial"
    assert movement["quantity_delta"] == "12.000"
    assert movement["reference_type"] == "product"
    assert movement["reference_id"] == product_id

    assert StockBalance.objects.get(shop=shop, product_id=product_id).quantity == Decimal("12.000")
    assert StockMovement.objects.filter(shop=shop, product_id=product_id).count() == 1


def test_products_api_initial_stock_validation_is_atomic() -> None:
    owner, shop = _tenant()
    client = _client(owner)

    for index, invalid in enumerate(("1.5", "-1", "abc", None, True)):
        response = client.post(
            "/api/v1/products",
            {
                "name": "Yaroqsiz qoldiq",
                "sku": f"BAD-INIT-{index}",
                "barcode": f"478000000091{index}",
                "initial_quantity": invalid,
            },
            format="json",
        )
        assert response.status_code == 422, (invalid, response.json())
        error = response.json()["error"]
        assert error["code"] == "invalid_quantity"
        assert error["details"] == {"field": "initial_quantity"}

    assert Product.objects.filter(shop=shop).count() == 0
    assert StockBalance.objects.filter(shop=shop).count() == 0
    assert StockMovement.objects.filter(shop=shop).count() == 0


def test_product_image_upload(settings: Any, tmp_path: Any) -> None:
    settings.MEDIA_ROOT = str(tmp_path)
    owner, _ = _tenant()
    client = _client(owner)
    product = _create_product_via_api(client)

    response = client.post(
        f"/api/v1/products/{product['id']}/image",
        {"image": _png()},
        format="multipart",
    )
    assert response.status_code == 200, response.json()
    image_url = response.json()["data"]["image"]
    assert image_url is not None
    assert "/media/products/" in image_url
    assert image_url.startswith("http://testserver/")
    image_name = Product.objects.get(pk=product["id"]).image.name
    assert image_name is not None and image_name.startswith("products/")

    served = client.get(urlsplit(image_url).path)
    assert served.status_code == 200
    assert served["Content-Type"] == "image/png"
    streamed = cast(Iterator[bytes], cast(StreamingHttpResponse, served).streaming_content)
    assert b"".join(streamed).startswith(b"\x89PNG\r\n\x1a\n")

    invalid = client.post(
        f"/api/v1/products/{product['id']}/image",
        {"image": SimpleUploadedFile("bad.txt", b"not an image")},
        format="multipart",
    )
    assert invalid.status_code == 422


def test_products_pagination_uses_cursor() -> None:
    owner, _ = _tenant()
    client = _client(owner)
    for i in range(5):
        _create_product_via_api(
            client,
            name=f"Mahsulot {i}",
            sku=f"SKU-{i}",
            barcode=f"BC-{i}",
        )

    first = client.get("/api/v1/products?limit=2").json()
    assert len(first["data"]) == 2
    assert first["page"]["has_more"] is True
    second = client.get(f"/api/v1/products?limit=2&cursor={first['page']['next_cursor']}").json()
    assert len(second["data"]) == 2
    third = client.get(f"/api/v1/products?limit=2&cursor={second['page']['next_cursor']}").json()
    assert len(third["data"]) == 1
    assert third["page"]["next_cursor"] is None
    assert client.get("/api/v1/products?cursor=%25%25%25").status_code == 422


def test_cross_tenant_catalog_access_is_404() -> None:
    owner_a, shop_a = _tenant("Shop A")
    owner_b, _shop_b = _tenant("Shop B")
    client_a = _client(owner_a)
    client_b = _client(owner_b)

    category = client_a.post("/api/v1/categories", {"name": "A cat"}, format="json").json()["data"]
    supplier = client_a.post("/api/v1/suppliers", {"name": "A sup"}, format="json").json()["data"]
    product = _create_product_via_api(client_a, category_id=category["id"])
    tier = client_a.post(
        f"/api/v1/products/{product['id']}/tiers",
        {"min_quantity": 5, "price": "1000.00"},
        format="json",
    ).json()["data"]

    # Shop B lists are empty.
    assert client_b.get("/api/v1/categories").json()["data"] == []
    assert client_b.get("/api/v1/products").json()["data"] == []
    assert client_b.get("/api/v1/suppliers").json()["data"] == []

    checks = [
        ("get", f"/api/v1/categories/{category['id']}", None),
        ("patch", f"/api/v1/categories/{category['id']}", {"name": "Hack"}),
        ("delete", f"/api/v1/categories/{category['id']}", None),
        ("get", f"/api/v1/suppliers/{supplier['id']}", None),
        ("patch", f"/api/v1/suppliers/{supplier['id']}", {"name": "Hack"}),
        ("get", f"/api/v1/products/{product['id']}", None),
        ("patch", f"/api/v1/products/{product['id']}", {"name": "Hack"}),
        ("delete", f"/api/v1/products/{product['id']}", None),
        ("post", f"/api/v1/products/{product['id']}/archive", None),
        ("post", f"/api/v1/products/{product['id']}/unarchive", None),
        ("get", f"/api/v1/products/{product['id']}/tiers", None),
        ("post", f"/api/v1/products/{product['id']}/tiers", {"min_quantity": 3, "price": "1.00"}),
        ("delete", f"/api/v1/products/{product['id']}/tiers/{tier['id']}", None),
    ]
    for method, path, payload in checks:
        response = getattr(client_b, method)(path, payload, format="json")
        assert response.status_code == 404, (method, path, response.status_code, response.content)
        error = response.json()["error"]
        assert error["code"] == "not_found"
        assert error["request_id"]

    # Foreign category references are also 404 on create/update.
    foreign_ref = client_b.post(
        "/api/v1/products",
        {"name": "X", "category_id": category["id"]},
        format="json",
    )
    assert foreign_ref.status_code == 404

    # Nothing in tenant A was modified.
    assert Category.objects.get(pk=category["id"]).name == "A cat"
    assert Supplier.objects.get(pk=supplier["id"]).name == "A sup"
    assert Product.objects.get(pk=product["id"]).name == "Shakar 1kg"
    assert ProductPriceTier.objects.filter(pk=tier["id"]).exists()
    assert shop_a.products.count() == 1
