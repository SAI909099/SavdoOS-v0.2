"""Suppliers for purchases."""

from typing import Any

from catalog.models import Supplier
from core.errors import Conflict, NotFound, ValidationError
from shops.models import Shop


def _clean(name: str, phone: str) -> tuple[str, str]:
    clean_name = name.strip()
    if not clean_name:
        raise ValidationError("Nom kiritilishi kerak")
    if len(clean_name) > 150:
        raise ValidationError("Nom juda uzun")
    return clean_name, phone.strip()


def list_suppliers(shop: Shop) -> list[Supplier]:
    return list(Supplier.objects.filter(shop=shop).order_by("name"))


def get_supplier(shop: Shop, supplier_id: Any) -> Supplier:
    try:
        return Supplier.objects.get(shop=shop, pk=supplier_id)
    except (Supplier.DoesNotExist, ValueError):
        raise NotFound("Yetkazib beruvchi topilmadi") from None


def create_supplier(shop: Shop, name: str, phone: str = "") -> Supplier:
    clean_name, clean_phone = _clean(name, phone)
    if Supplier.objects.filter(shop=shop, name__iexact=clean_name).exists():
        raise Conflict("Bu yetkazib beruvchi allaqachon mavjud", code="supplier_already_exists")
    return Supplier.objects.create(shop=shop, name=clean_name, phone=clean_phone)


def update_supplier(
    shop: Shop,
    supplier_id: Any,
    *,
    name: str | None = None,
    phone: str | None = None,
) -> Supplier:
    try:
        supplier = Supplier.objects.get(shop=shop, pk=supplier_id)
    except Supplier.DoesNotExist:
        raise NotFound("Yetkazib beruvchi topilmadi") from None
    if name is not None:
        clean_name, _ = _clean(name, supplier.phone)
        duplicate = Supplier.objects.filter(shop=shop, name__iexact=clean_name).exclude(
            pk=supplier.pk
        )
        if duplicate.exists():
            raise Conflict("Bu yetkazib beruvchi allaqachon mavjud", code="supplier_already_exists")
        supplier.name = clean_name
    if phone is not None:
        supplier.phone = phone.strip()
    supplier.save(update_fields=["name", "phone", "updated_at"])
    return supplier
