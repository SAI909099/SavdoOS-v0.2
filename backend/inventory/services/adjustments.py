"""Manual stock adjustments with a required reason code (BR-INV-07)."""

from decimal import Decimal
from typing import Any

from django.db import transaction

from accounts.models import User
from catalog.models import PackTemplate, ProductVariant
from catalog.services.products import get_product
from catalog.services.variants import lock_pack_template_for_use
from core.audit import log_audit
from core.errors import ValidationError
from core.quantities import validate_whole_quantity
from inventory.models import ADJUSTMENT_REASON_CODES, StockMovement
from inventory.services.stock import (
    current_stock_for,
    default_location,
    record_movement,
)
from shops.models import Shop

ZERO = Decimal("0")


@transaction.atomic
def create_adjustment(
    shop: Shop,
    actor: User | None,
    *,
    product_id: Any,
    quantity_delta: Decimal,
    reason_code: str,
    note: str = "",
    variant_id: Any = None,
    pack_template_id: Any = None,
) -> StockMovement:
    quantity_delta = validate_whole_quantity(
        quantity_delta,
        field="Miqdor o'zgarishi",
        error_field="quantity_delta",
        allow_negative=True,
    )
    if reason_code not in ADJUSTMENT_REASON_CODES:
        raise ValidationError(
            "Sabab kodi noto'g'ri",
            details={"allowed": list(ADJUSTMENT_REASON_CODES)},
        )
    product = get_product(shop, product_id)
    if (variant_id is None) != (pack_template_id is None):
        raise ValidationError("Variant va pachka tarkibi birga kiritilishi kerak")
    variant: ProductVariant | None = None
    template: PackTemplate | None = None
    composition: list[dict[str, int]] = []
    if variant_id is not None:
        variant, template, composition = lock_pack_template_for_use(
            shop,
            product.id,
            variant_id,
            pack_template_id,
        )
    location = default_location(shop)
    movement = record_movement(
        shop=shop,
        actor=actor,
        product=product,
        location=location,
        quantity_delta=quantity_delta,
        movement_type=StockMovement.MovementType.ADJUSTMENT,
        reason_code=reason_code,
        note=note.strip(),
        variant=variant,
        pack_template=template,
        composition_snapshot=composition,
    )
    log_audit(
        shop=shop,
        actor=actor,
        action="stock.adjusted",
        entity="product",
        entity_id=product.id,
        before=None,
        after={
            "product_id": str(product.id),
            "variant_id": str(variant.id) if variant else None,
            "pack_template_id": str(template.id) if template else None,
            "composition": composition,
            "quantity_delta": str(quantity_delta),
            "reason_code": reason_code,
            "note": note.strip(),
            "balance_after": str(current_stock_for(shop, product)),
        },
    )
    return movement
