"""Product catalog services, tier management and search (BR-PRC-*, BR-TEN-*)."""

from decimal import Decimal, InvalidOperation
from typing import Any
from uuid import UUID

from django.db import transaction
from django.db.models import DecimalField, F, OuterRef, Q, QuerySet, Subquery, Sum, Value
from django.db.models.functions import Coalesce

from catalog.models import Category, Product, ProductPriceTier
from core.audit import log_audit
from core.errors import Conflict, InvalidQuantity, NotFound, ValidationError
from core.quantities import validate_whole_quantity
from shops.models import Shop

ZERO = Decimal("0")
PRICE_FIELDS = ("cost_price", "retail_price", "wholesale_price")


def _clean_text(value: str | None, *, field: str, max_length: int) -> str:
    if value is None:
        return ""
    clean = value.strip()
    if len(clean) > max_length:
        raise ValidationError(f"{field} juda uzun")
    return clean


def _validate_name(name: str) -> str:
    clean = name.strip()
    if not clean:
        raise ValidationError("Mahsulot nomi kiritilishi kerak")
    if len(clean) > 200:
        raise ValidationError("Mahsulot nomi juda uzun")
    return clean


def _get_category(shop: Shop, category_id: Any) -> Category:
    try:
        return Category.objects.get(shop=shop, pk=category_id)
    except (Category.DoesNotExist, ValueError):
        raise NotFound("Kategoriya topilmadi") from None


def _check_money(value: Decimal, field: str) -> Decimal:
    if value < ZERO:
        raise ValidationError(f"{field} manfiy bo'lishi mumkin emas")
    return value


def _validate_pack_size(value: Any) -> int:
    message = "pachka hajmi musbat butun son bo'lishi kerak"
    details = {"field": "pack_size"}
    if isinstance(value, bool) or value is None:
        raise InvalidQuantity(message, details=details)
    try:
        parsed = Decimal(str(value).strip())
    except (InvalidOperation, ValueError, AttributeError):
        raise InvalidQuantity(message, details=details) from None
    if not parsed.is_finite() or parsed != parsed.to_integral_value() or parsed < 1:
        raise InvalidQuantity(message, details=details)
    return int(parsed)


def get_product(shop: Shop, product_id: Any) -> Product:
    try:
        return Product.objects.select_related("category").get(shop=shop, pk=product_id)
    except (Product.DoesNotExist, ValueError):
        raise NotFound("Mahsulot topilmadi") from None


def _assert_unique(
    shop: Shop,
    *,
    sku: str | None,
    barcode: str | None,
    exclude_id: Any = None,
) -> None:
    qs = Product.objects.filter(shop=shop)
    if exclude_id is not None:
        qs = qs.exclude(pk=exclude_id)
    if sku and qs.filter(sku=sku).exists():
        raise Conflict("Bu SKU allaqachon mavjud", code="sku_already_exists")
    if barcode and qs.filter(barcode=barcode).exists():
        raise Conflict("Bu shtrix-kod allaqachon mavjud", code="barcode_already_exists")


@transaction.atomic
def create_product(
    shop: Shop,
    actor: Any,
    *,
    name: str,
    category_id: Any = None,
    sku: str | None = None,
    barcode: str | None = None,
    cost_price: Decimal = ZERO,
    retail_price: Decimal = ZERO,
    wholesale_price: Decimal = ZERO,
    min_stock: Decimal = ZERO,
    pack_size: Any = 1,
    initial_quantity: Any = ZERO,
    image: Any = None,
) -> Product:
    clean_name = _validate_name(name)
    clean_pack_size = _validate_pack_size(pack_size)
    clean_initial_quantity = validate_whole_quantity(
        initial_quantity,
        field="pachkalar soni",
        error_field="initial_quantity",
        allow_zero=True,
    ).quantize(Decimal("0.001"))
    category = _get_category(shop, category_id) if category_id else None
    clean_sku = _clean_text(sku, field="SKU", max_length=100)
    clean_barcode = _clean_text(barcode, field="Shtrix-kod", max_length=50)
    _assert_unique(shop, sku=clean_sku, barcode=clean_barcode)

    for value, field in (
        (cost_price, "cost_price"),
        (retail_price, "retail_price"),
        (wholesale_price, "wholesale_price"),
    ):
        _check_money(value, field)
    if min_stock < ZERO:
        raise ValidationError("min_stock manfiy bo'lishi mumkin emas")

    product = Product.objects.create(
        shop=shop,
        name=clean_name,
        category=category,
        sku=clean_sku,
        barcode=clean_barcode,
        cost_price=cost_price,
        retail_price=retail_price,
        wholesale_price=wholesale_price,
        min_stock=min_stock,
        pack_size=clean_pack_size,
        image=image,
    )
    log_audit(
        shop=shop,
        actor=actor,
        action="product.created",
        entity="product",
        entity_id=product.id,
        after={
            "name": product.name,
            "retail_price": str(product.retail_price),
            "pack_size": product.pack_size,
            "initial_quantity": str(clean_initial_quantity),
        },
    )
    # A zero balance makes the new product visible in Ombor before its first receipt.
    from inventory.services.stock import default_location, ensure_balance, record_movement

    ensure_balance(shop, product)
    if clean_initial_quantity > ZERO:
        record_movement(
            shop=shop,
            actor=actor,
            product=product,
            location=default_location(shop),
            quantity_delta=clean_initial_quantity,
            movement_type="initial",
            reference_type="product",
            reference_id=product.id,
            unit_cost=product.cost_price,
            note="Boshlang'ich qoldiq",
        )
    return product


@transaction.atomic
def update_product(
    shop: Shop,
    actor: Any,
    product_id: Any,
    *,
    data: dict[str, Any],
) -> Product:
    product = get_product(shop, product_id)

    if "name" in data:
        product.name = _validate_name(data["name"])
    if "category_id" in data:
        category_id = data["category_id"]
        product.category = _get_category(shop, category_id) if category_id else None

    sku = product.sku
    barcode = product.barcode
    if "sku" in data:
        sku = _clean_text(data["sku"], field="SKU", max_length=100)
    if "barcode" in data:
        barcode = _clean_text(data["barcode"], field="Shtrix-kod", max_length=50)
    _assert_unique(shop, sku=sku, barcode=barcode, exclude_id=product.pk)
    product.sku = sku
    product.barcode = barcode

    price_before: dict[str, str] = {}
    price_after: dict[str, str] = {}
    for field in PRICE_FIELDS:
        if field in data:
            value = _check_money(data[field], field)
            if value != getattr(product, field):
                price_before[field] = str(getattr(product, field))
                price_after[field] = str(value)
            setattr(product, field, value)
    if "min_stock" in data:
        value = data["min_stock"]
        if value < ZERO:
            raise ValidationError("min_stock manfiy bo'lishi mumkin emas")
        product.min_stock = value
    if "pack_size" in data:
        product.pack_size = _validate_pack_size(data["pack_size"])

    product.save()
    if price_after:
        log_audit(
            shop=shop,
            actor=actor,
            action="product.price_changed",
            entity="product",
            entity_id=product.id,
            before=price_before,
            after=price_after,
        )
    return product


def set_product_image(shop: Shop, actor: Any, product_id: Any, image: Any) -> Product:
    product = get_product(shop, product_id)
    product.image = image
    product.save(update_fields=["image", "updated_at"])
    log_audit(
        shop=shop,
        actor=actor,
        action="product.image_changed",
        entity="product",
        entity_id=product.id,
    )
    return product


@transaction.atomic
def archive_product(shop: Shop, actor: Any, product_id: Any) -> Product:
    product = get_product(shop, product_id)
    if not product.is_archived:
        product.is_archived = True
        product.save(update_fields=["is_archived", "updated_at"])
        log_audit(
            shop=shop,
            actor=actor,
            action="product.archived",
            entity="product",
            entity_id=product.id,
            after={"is_archived": True},
        )
    return product


@transaction.atomic
def unarchive_product(shop: Shop, actor: Any, product_id: Any) -> Product:
    product = get_product(shop, product_id)
    if product.is_archived:
        product.is_archived = False
        product.save(update_fields=["is_archived", "updated_at"])
        log_audit(
            shop=shop,
            actor=actor,
            action="product.unarchived",
            entity="product",
            entity_id=product.id,
            after={"is_archived": False},
        )
    return product


def _parse_uuid(value: str, field: str) -> UUID:
    try:
        return UUID(str(value))
    except (ValueError, AttributeError, TypeError):
        raise ValidationError(f"{field} noto'g'ri") from None


def list_products(
    shop: Shop,
    *,
    q: str | None = None,
    barcode: str | None = None,
    category_id: str | None = None,
    low_stock: bool = False,
    include_archived: bool = False,
) -> QuerySet[Product]:
    qs = Product.objects.filter(shop=shop).select_related("category")
    from inventory.models import StockBalance

    stock_subquery = Subquery(
        StockBalance.objects.filter(shop=shop, product=OuterRef("pk"))
        .values("product")
        .annotate(total=Sum("quantity"))
        .values("total")[:1],
        output_field=DecimalField(max_digits=14, decimal_places=3),
    )
    qs = qs.annotate(stock_quantity=Coalesce(stock_subquery, Value(ZERO)))
    if not include_archived:
        qs = qs.filter(is_archived=False)
    if barcode and barcode.strip():
        qs = qs.filter(barcode=barcode.strip())
    if q and q.strip():
        needle = q.strip()
        qs = qs.filter(
            Q(name__icontains=needle) | Q(sku__icontains=needle) | Q(barcode__icontains=needle)
        )
    if category_id:
        if category_id == "none":
            qs = qs.filter(category__isnull=True)
        else:
            qs = qs.filter(category_id=_parse_uuid(category_id, "category_id"))
    if low_stock:
        qs = qs.filter(
            min_stock__gt=0,
            stock_quantity__lte=F("min_stock"),
        )
    return qs.order_by("name", "id")


@transaction.atomic
def add_price_tier(
    shop: Shop,
    product_id: Any,
    *,
    min_quantity: int,
    price: Decimal,
) -> ProductPriceTier:
    product = get_product(shop, product_id)
    if min_quantity < 2:
        raise ValidationError("Pog'ona miqdori kamida 2 bo'lishi kerak")
    if price < ZERO:
        raise ValidationError("Narx manfiy bo'lishi mumkin emas")
    if ProductPriceTier.objects.filter(product=product, min_quantity=min_quantity).exists():
        raise Conflict("Bu pog'ona allaqachon mavjud", code="tier_already_exists")
    return ProductPriceTier.objects.create(
        product=product,
        min_quantity=min_quantity,
        price=price,
    )


def remove_price_tier(shop: Shop, product_id: Any, tier_id: Any) -> None:
    product = get_product(shop, product_id)
    try:
        tier = ProductPriceTier.objects.get(pk=tier_id, product=product)
    except (ProductPriceTier.DoesNotExist, ValueError):
        raise NotFound("Pog'ona topilmadi") from None
    tier.delete()
