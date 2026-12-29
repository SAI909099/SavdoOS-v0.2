"""Stock ledger primitives shared by purchases, adjustments and (M4) sales/returns.

Callers must be inside ``transaction.atomic``. Balances are always locked with
SELECT FOR UPDATE before changing, and every change writes one movement row.
"""

from datetime import date
from decimal import Decimal
from typing import Any

from django.db.models import QuerySet, Sum

from accounts.models import User
from catalog.models import PackTemplate, Product, ProductVariant
from catalog.services.products import get_product
from core.errors import InsufficientStock, ValidationError
from core.quantities import validate_whole_quantity
from inventory.models import StockBalance, StockMovement
from shops.models import Location, Shop

ZERO = Decimal("0")


def default_location(shop: Shop) -> Location:
    location = shop.locations.filter(is_default=True).first()
    if location is None:
        raise ValidationError("Do'konning asosiy ombori topilmadi")
    return location


def _validate_stock_identity(
    shop: Shop,
    location: Location,
    product: Product,
    variant: ProductVariant | None,
    pack_template: PackTemplate | None,
) -> None:
    if product.shop_id != shop.id or location.shop_id != shop.id:
        raise ValidationError("Ombor identifikatori noto'g'ri")
    if (variant is None) != (pack_template is None):
        raise ValidationError("Variant va pachka tarkibi birga kiritilishi kerak")
    if variant is not None and (
        variant.shop_id != shop.id
        or variant.product_id != product.id
        or pack_template is None
        or pack_template.shop_id != shop.id
        or pack_template.variant_id != variant.id
    ):
        raise ValidationError("Variant yoki pachka tarkibi mahsulotga mos emas")


def lock_balance(
    shop: Shop,
    location: Location,
    product: Product,
    *,
    variant: ProductVariant | None = None,
    pack_template: PackTemplate | None = None,
) -> StockBalance:
    """Get the balance row locked, creating a zero row if it does not exist yet."""
    _validate_stock_identity(shop, location, product, variant, pack_template)
    balance = (
        StockBalance.objects.select_for_update()
        .filter(
            shop=shop,
            location=location,
            product=product,
            variant=variant,
            pack_template=pack_template,
        )
        .first()
    )
    if balance is None:
        StockBalance.objects.get_or_create(
            shop=shop,
            location=location,
            product=product,
            variant=variant,
            pack_template=pack_template,
        )
        balance = StockBalance.objects.select_for_update().get(
            shop=shop,
            location=location,
            product=product,
            variant=variant,
            pack_template=pack_template,
        )
    return balance


def ensure_balance(
    shop: Shop,
    product: Product,
    location: Location | None = None,
    *,
    variant: ProductVariant | None = None,
    pack_template: PackTemplate | None = None,
) -> StockBalance:
    """Create the zero-quantity balance row shown for a newly created product."""
    location = location or default_location(shop)
    _validate_stock_identity(shop, location, product, variant, pack_template)
    balance, _ = StockBalance.objects.get_or_create(
        shop=shop,
        location=location,
        product=product,
        variant=variant,
        pack_template=pack_template,
    )
    return balance


def record_movement(
    *,
    shop: Shop,
    actor: User | None,
    product: Product,
    location: Location,
    quantity_delta: Decimal,
    movement_type: str,
    reason_code: str = "",
    reference_type: str = "",
    reference_id: Any = None,
    unit_cost: Decimal | None = None,
    note: str = "",
    variant: ProductVariant | None = None,
    pack_template: PackTemplate | None = None,
    composition_snapshot: list[dict[str, int]] | None = None,
) -> StockMovement:
    """Lock the balance, apply the delta and append exactly one ledger row.

    Never allows the balance to go below zero in v0.1 (BR-INV-04).
    """
    quantity_delta = validate_whole_quantity(
        quantity_delta,
        field="Miqdor o'zgarishi",
        error_field="quantity_delta",
        allow_negative=True,
    )
    if movement_type == StockMovement.MovementType.ADJUSTMENT and not reason_code:
        raise ValidationError("Tuzatish uchun sabab kodi kiritilishi kerak")
    if (variant is None) != (pack_template is None):
        raise ValidationError("Variant va pachka tarkibi birga kiritilishi kerak")

    balance = lock_balance(
        shop,
        location,
        product,
        variant=variant,
        pack_template=pack_template,
    )
    new_quantity = balance.quantity + quantity_delta
    if new_quantity < ZERO:
        raise InsufficientStock(
            details={
                "product_id": str(product.id),
                "requested": str(-quantity_delta),
                "available": str(balance.quantity),
            }
        )
    balance.quantity = new_quantity
    balance.save(update_fields=["quantity", "updated_at"])

    return StockMovement.objects.create(
        shop=shop,
        variant=variant,
        pack_template=pack_template,
        composition_snapshot=composition_snapshot or [],
        location=location,
        product=product,
        quantity_delta=quantity_delta,
        movement_type=movement_type,
        reason_code=reason_code,
        reference_type=reference_type,
        reference_id=reference_id,
        unit_cost=unit_cost,
        note=note,
        created_by=actor,
    )


def list_stock(shop: Shop) -> QuerySet[StockBalance]:
    return (
        StockBalance.objects.filter(shop=shop, product__is_archived=False)
        .select_related("product", "location", "variant", "pack_template")
        .prefetch_related("pack_template__composition")
        .order_by("product__name", "product_id", "variant_id", "pack_template_id")
    )


def list_movements(
    shop: Shop,
    *,
    product_id: str | None = None,
    movement_type: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
) -> QuerySet[StockMovement]:
    qs = StockMovement.objects.filter(shop=shop).select_related(
        "product",
        "location",
        "created_by",
        "variant",
        "pack_template",
    )
    qs = qs.prefetch_related("pack_template__composition")
    if product_id:
        get_product(shop, product_id)  # scoped 404 for another tenant's product
        qs = qs.filter(product_id=product_id)
    if movement_type:
        if movement_type not in StockMovement.MovementType.values:
            raise ValidationError("Harakat turi noto'g'ri")
        qs = qs.filter(movement_type=movement_type)
    if date_from:
        qs = qs.filter(created_at__date__gte=_parse_date(date_from, "from"))
    if date_to:
        qs = qs.filter(created_at__date__lte=_parse_date(date_to, "to"))
    return qs.order_by("-created_at", "-id")


def _parse_date(raw: str, field: str) -> date:
    try:
        return date.fromisoformat(raw)
    except ValueError:
        raise ValidationError(f"{field} sanasi noto'g'ri (YYYY-MM-DD)") from None


def low_stock(shop: Shop) -> QuerySet[Product]:
    """Products whose total on-hand quantity is <= min_stock (min_stock > 0)."""
    from django.db.models import DecimalField, F, OuterRef, Subquery, Sum, Value
    from django.db.models.functions import Coalesce

    quantity = Subquery(
        StockBalance.objects.filter(shop=shop, product=OuterRef("pk"))
        .values("product")
        .annotate(total=Sum("quantity"))
        .values("total")[:1],
        output_field=DecimalField(max_digits=14, decimal_places=3),
    )
    return (
        Product.objects.filter(shop=shop, is_archived=False, min_stock__gt=0)
        .annotate(stock_quantity=Coalesce(quantity, Value(ZERO)))
        .filter(stock_quantity__lte=F("min_stock"))
        .order_by("name", "id")
    )


def current_stock_for(shop: Shop, product: Product) -> Decimal:
    total = StockBalance.objects.filter(shop=shop, product=product).aggregate(
        total=Sum("quantity")
    )["total"]
    return total if total is not None else ZERO
