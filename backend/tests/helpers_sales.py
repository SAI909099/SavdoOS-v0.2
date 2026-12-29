"""Shared builders for M4 sales/customer tests."""

from decimal import Decimal
from typing import Any
from uuid import uuid4

from accounts.models import User
from catalog.models import Product
from catalog.services import add_price_tier, create_product
from inventory.services import create_purchase
from shops.models import Shop
from shops.services.create_shop import create_shop_with_owner
from tests.factories import make_user


def make_tenant(name: str = "Baraka Savdo") -> tuple[User, Shop]:
    owner = make_user()
    shop = create_shop_with_owner(owner=owner, name=name)
    return owner, shop


def make_product(
    shop: Shop,
    owner: User,
    name: str = "Shakar",
    *,
    cost: str = "8000.00",
    retail: str = "10000.00",
    wholesale: str = "9000.00",
    stock: str = "10.000",
    tiers: list[tuple[int, str]] | None = None,
    pack_size: int = 1,
) -> Product:
    token = uuid4().hex[:8]
    product = create_product(
        shop,
        owner,
        name=name,
        sku=f"SKU-{name}-{token}",
        barcode=f"BC-{name}-{token}",
        cost_price=Decimal(cost),
        retail_price=Decimal(retail),
        wholesale_price=Decimal(wholesale),
        pack_size=pack_size,
    )
    for min_quantity, price in tiers or []:
        add_price_tier(
            shop,
            product.id,
            min_quantity=min_quantity,
            price=Decimal(price),
        )
    if Decimal(stock) > 0:
        add_stock(shop, owner, product, stock, unit_cost=cost)
    return product


def add_stock(
    shop: Shop,
    owner: User,
    product: Product,
    quantity: str = "10.000",
    *,
    unit_cost: str = "8000.00",
) -> None:
    create_purchase(
        shop,
        owner,
        items=[
            {
                "product_id": product.id,
                "quantity": Decimal(quantity),
                "unit_cost": Decimal(unit_cost),
            }
        ],
        note="Test partiyasi",
    )


def line(
    product: Product,
    quantity: str = "1",
    pricing_mode: str = "retail",
    **overrides: Any,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "product_id": product.id,
        "quantity": Decimal(quantity),
        "pricing_mode": pricing_mode,
    }
    payload.update(overrides)
    return payload
