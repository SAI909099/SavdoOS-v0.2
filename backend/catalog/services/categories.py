"""Flat categories per shop (no nesting in v0.1)."""

from typing import Any

from catalog.models import Category
from core.errors import Conflict, NotFound, ValidationError
from shops.models import Shop


def _clean_name(name: str) -> str:
    clean = name.strip()
    if not clean:
        raise ValidationError("Kategoriya nomi kiritilishi kerak")
    if len(clean) > 100:
        raise ValidationError("Kategoriya nomi juda uzun")
    return clean


def list_categories(shop: Shop) -> list[Category]:
    return list(Category.objects.filter(shop=shop).order_by("name"))


def create_category(shop: Shop, name: str) -> Category:
    clean = _clean_name(name)
    if Category.objects.filter(shop=shop, name__iexact=clean).exists():
        raise Conflict("Bu kategoriya allaqachon mavjud", code="category_already_exists")
    return Category.objects.create(shop=shop, name=clean)


def get_category(shop: Shop, category_id: Any) -> Category:
    try:
        return Category.objects.get(shop=shop, pk=category_id)
    except Category.DoesNotExist:
        raise NotFound("Kategoriya topilmadi") from None


def rename_category(shop: Shop, category_id: Any, name: str) -> Category:
    category = get_category(shop, category_id)
    clean = _clean_name(name)
    duplicate = Category.objects.filter(shop=shop, name__iexact=clean).exclude(pk=category.pk)
    if duplicate.exists():
        raise Conflict("Bu kategoriya allaqachon mavjud", code="category_already_exists")
    category.name = clean
    category.save(update_fields=["name", "updated_at"])
    return category


def delete_category(shop: Shop, category_id: Any) -> None:
    category = get_category(shop, category_id)
    if category.products.exists():
        raise Conflict(
            "Kategoriyada mahsulotlar bor",
            code="category_in_use",
        )
    category.delete()
