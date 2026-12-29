"""Product variants and footwear pack-template services."""

from typing import Any

from django.db import IntegrityError, transaction

from catalog.models import PackCompositionLine, PackTemplate, Product, ProductVariant
from core.errors import Conflict, NotFound, ValidationError
from shops.models import Shop


def _clean_text(value: Any, *, field: str, max_length: int, required: bool = False) -> str:
    if not isinstance(value, str):
        raise ValidationError(f"{field} noto'g'ri")
    clean = value.strip()
    if required and not clean:
        raise ValidationError(f"{field} kiritilishi kerak")
    if len(clean) > max_length:
        raise ValidationError(f"{field} juda uzun")
    return clean


def _get_product(shop: Shop, product_id: Any) -> Product:
    try:
        return Product.objects.get(shop=shop, pk=product_id)
    except (Product.DoesNotExist, ValueError):
        raise NotFound("Mahsulot topilmadi") from None


def get_variant(shop: Shop, variant_id: Any) -> ProductVariant:
    try:
        return ProductVariant.objects.select_related("product").get(shop=shop, pk=variant_id)
    except (ProductVariant.DoesNotExist, ValueError):
        raise NotFound("Variant topilmadi") from None


def list_variants(shop: Shop, product_id: Any) -> list[ProductVariant]:
    product = _get_product(shop, product_id)
    return list(
        ProductVariant.objects.filter(shop=shop, product=product, is_archived=False).order_by(
            "color",
            "id",
        )
    )


def create_variant(
    shop: Shop,
    product_id: Any,
    *,
    color: str,
    sku: str = "",
    barcode: str = "",
) -> ProductVariant:
    product = _get_product(shop, product_id)
    clean_color = _clean_text(color, field="Rang", max_length=80, required=True)
    clean_sku = _clean_text(sku, field="SKU", max_length=100)
    clean_barcode = _clean_text(barcode, field="Shtrix-kod", max_length=50)

    if ProductVariant.objects.filter(product=product, color__iexact=clean_color).exists():
        raise Conflict("Bu rangdagi variant allaqachon mavjud", code="variant_already_exists")
    if clean_sku and (
        ProductVariant.objects.filter(shop=shop, sku=clean_sku).exists()
        or Product.objects.filter(shop=shop, sku=clean_sku).exists()
    ):
        raise Conflict("Bu SKU allaqachon mavjud", code="sku_already_exists")
    if clean_barcode and (
        ProductVariant.objects.filter(shop=shop, barcode=clean_barcode).exists()
        or Product.objects.filter(shop=shop, barcode=clean_barcode).exists()
    ):
        raise Conflict("Bu shtrix-kod allaqachon mavjud", code="barcode_already_exists")

    try:
        with transaction.atomic():
            return ProductVariant.objects.create(
                shop=shop,
                product=product,
                color=clean_color,
                sku=clean_sku,
                barcode=clean_barcode,
            )
    except IntegrityError:
        if ProductVariant.objects.filter(product=product, color__iexact=clean_color).exists():
            raise Conflict(
                "Bu rangdagi variant allaqachon mavjud",
                code="variant_already_exists",
            ) from None
        if (
            clean_sku
            and ProductVariant.objects.filter(
                shop=shop,
                sku=clean_sku,
            ).exists()
        ):
            raise Conflict("Bu SKU allaqachon mavjud", code="sku_already_exists") from None
        if (
            clean_barcode
            and ProductVariant.objects.filter(
                shop=shop,
                barcode=clean_barcode,
            ).exists()
        ):
            raise Conflict(
                "Bu shtrix-kod allaqachon mavjud",
                code="barcode_already_exists",
            ) from None
        raise


def list_pack_templates(shop: Shop, variant_id: Any) -> list[PackTemplate]:
    variant = get_variant(shop, variant_id)
    return list(
        PackTemplate.objects.filter(shop=shop, variant=variant)
        .prefetch_related("composition")
        .order_by("name", "id")
    )


def get_pack_template(shop: Shop, template_id: Any) -> PackTemplate:
    try:
        return (
            PackTemplate.objects.filter(shop=shop)
            .select_related("variant", "variant__product")
            .prefetch_related("composition")
            .get(pk=template_id)
        )
    except (PackTemplate.DoesNotExist, ValueError):
        raise NotFound("Pachka tarkibi topilmadi") from None


@transaction.atomic
def lock_pack_template_for_use(
    shop: Shop,
    product_id: Any,
    variant_id: Any,
    template_id: Any,
) -> tuple[ProductVariant, PackTemplate, list[dict[str, int]]]:
    """Lock a template, freeze its composition, and return a transaction snapshot."""
    product = _get_product(shop, product_id)
    try:
        variant = ProductVariant.objects.select_for_update().get(
            shop=shop,
            product=product,
            pk=variant_id,
            is_archived=False,
        )
        template = (
            PackTemplate.objects.select_for_update()
            .filter(shop=shop, variant=variant)
            .get(pk=template_id)
        )
    except (ProductVariant.DoesNotExist, PackTemplate.DoesNotExist, ValueError):
        raise NotFound("Variant yoki pachka tarkibi topilmadi") from None

    composition = [
        {"size": line.size, "pairs": line.pairs}
        for line in template.composition.order_by("size", "id")
    ]
    if not composition:
        raise ValidationError("Pachka tarkibida kamida bitta o'lcham bo'lishi kerak")
    if not template.is_locked:
        template.is_locked = True
        template.save(update_fields=["is_locked", "updated_at"])
    return variant, template, composition


def _clean_composition(lines: Any) -> list[tuple[int, int]]:
    if not isinstance(lines, list) or not lines:
        raise ValidationError("Pachka tarkibida kamida bitta o'lcham bo'lishi kerak")

    clean: list[tuple[int, int]] = []
    sizes: set[int] = set()
    for index, line in enumerate(lines):
        if not isinstance(line, dict):
            raise ValidationError(f"{index + 1}-qator noto'g'ri")
        size = line.get("size")
        pairs = line.get("pairs")
        if isinstance(size, bool) or not isinstance(size, int) or not 1 <= size <= 100:
            raise ValidationError(
                f"{index + 1}-qator o'lchami 1 dan 100 gacha butun son bo'lishi kerak"
            )
        if isinstance(pairs, bool) or not isinstance(pairs, int) or not 1 <= pairs <= 32767:
            raise ValidationError(f"{index + 1}-qator juftlik soni musbat butun son bo'lishi kerak")
        if size in sizes:
            raise ValidationError("Pachka tarkibida bir o'lcham ikki marta kiritilgan")
        sizes.add(size)
        clean.append((size, pairs))
    return sorted(clean)


def _clean_template_name(name: str) -> str:
    return _clean_text(name, field="Pachka nomi", max_length=100, required=True)


@transaction.atomic
def create_pack_template(
    shop: Shop,
    variant_id: Any,
    *,
    name: str,
    composition: Any,
) -> PackTemplate:
    variant = get_variant(shop, variant_id)
    clean_name = _clean_template_name(name)
    clean_lines = _clean_composition(composition)
    if PackTemplate.objects.filter(variant=variant, name__iexact=clean_name).exists():
        raise Conflict("Bu pachka nomi allaqachon mavjud", code="pack_template_already_exists")

    template = PackTemplate.objects.create(shop=shop, variant=variant, name=clean_name)
    PackCompositionLine.objects.bulk_create(
        [
            PackCompositionLine(shop=shop, template=template, size=size, pairs=pairs)
            for size, pairs in clean_lines
        ]
    )
    return get_pack_template(shop, template.pk)


@transaction.atomic
def update_pack_template(
    shop: Shop,
    template_id: Any,
    *,
    name: str,
    composition: Any,
) -> PackTemplate:
    try:
        template = (
            PackTemplate.objects.select_for_update()
            .filter(shop=shop)
            .select_related("variant", "variant__product")
            .prefetch_related("composition")
            .get(pk=template_id)
        )
    except (PackTemplate.DoesNotExist, ValueError):
        raise NotFound("Pachka tarkibi topilmadi") from None
    if template.is_locked:
        raise Conflict(
            "Ishlatilgan pachka tarkibini o'zgartirib bo'lmaydi; yangi tarkib yarating",
            code="pack_template_locked",
        )
    clean_name = _clean_template_name(name)
    clean_lines = _clean_composition(composition)
    if (
        PackTemplate.objects.filter(variant=template.variant, name__iexact=clean_name)
        .exclude(pk=template.pk)
        .exists()
    ):
        raise Conflict("Bu pachka nomi allaqachon mavjud", code="pack_template_already_exists")

    template.name = clean_name
    template.save(update_fields=["name", "updated_at"])
    template.composition.all().delete()
    PackCompositionLine.objects.bulk_create(
        [
            PackCompositionLine(shop=shop, template=template, size=size, pairs=pairs)
            for size, pairs in clean_lines
        ]
    )
    return get_pack_template(shop, template.pk)


@transaction.atomic
def delete_pack_template(shop: Shop, template_id: Any) -> None:
    try:
        template = PackTemplate.objects.select_for_update().get(shop=shop, pk=template_id)
    except (PackTemplate.DoesNotExist, ValueError):
        raise NotFound("Pachka tarkibi topilmadi") from None
    if template.is_locked:
        raise Conflict(
            "Ishlatilgan pachka tarkibini o'chirib bo'lmaydi",
            code="pack_template_locked",
        )
    template.delete()
