"""Purchases: receive goods, write ledger rows, track supplier debt and update cost.

BR-INV-06: a purchase updates ``product.cost_price`` only when the user explicitly
confirms "update cost". Everything happens in one transaction with gap-free
``P-YYYY-NNNNNN`` numbering.
"""

import uuid
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any
from uuid import UUID

from django.db import IntegrityError, transaction
from django.db.models import Count, DecimalField, QuerySet, Sum, Value
from django.db.models.functions import Coalesce
from django.utils import timezone

from accounts.models import User
from catalog.models import PackTemplate, Product, ProductVariant, Supplier
from catalog.services.products import get_product
from catalog.services.variants import lock_pack_template_for_use
from core.audit import log_audit
from core.documents import next_document_number
from core.errors import Conflict, NotFound, OverpaymentRejected, ValidationError
from core.quantities import validate_whole_quantity
from inventory.models import Purchase, PurchaseItem, PurchasePayment
from inventory.services.stock import default_location, record_movement
from shops.models import Shop

ZERO = Decimal("0")
CENT = Decimal("0.01")
MONEY_FIELD = DecimalField(max_digits=24, decimal_places=2)


def _get_supplier(shop: Shop, supplier_id: Any) -> Supplier:
    try:
        return Supplier.objects.get(shop=shop, pk=supplier_id)
    except (Supplier.DoesNotExist, ValueError):
        raise NotFound("Yetkazib beruvchi topilmadi") from None


def _coerce_decimal(value: Any, field: str) -> Decimal:
    if isinstance(value, bool) or value is None or value == "":
        raise ValidationError(f"{field} noto'g'ri")
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise ValidationError(f"{field} noto'g'ri") from None
    if not parsed.is_finite():
        raise ValidationError(f"{field} noto'g'ri")
    return parsed


def _coerce_uuid(value: Any, field: str) -> UUID:
    if isinstance(value, UUID):
        return value
    try:
        return UUID(str(value))
    except (ValueError, AttributeError, TypeError):
        raise ValidationError(f"{field} noto'g'ri") from None


def _parse_purchase_id(value: Any) -> UUID:
    try:
        return value if isinstance(value, UUID) else UUID(str(value))
    except (ValueError, AttributeError, TypeError):
        raise NotFound("Xarid topilmadi") from None


def _normalise_items(shop: Shop, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not items:
        raise ValidationError("Xarid kamida bitta qatordan iborat bo'lishi kerak")
    normalised: list[dict[str, Any]] = []
    ordered_items = sorted(
        items,
        key=lambda raw: (
            str(raw.get("product_id", "")),
            str(raw.get("variant_id", "")),
            str(raw.get("pack_template_id", "")),
        ),
    )
    for index, raw in enumerate(ordered_items):
        product = get_product(shop, raw["product_id"])
        quantity: Decimal = validate_whole_quantity(
            raw["quantity"],
            field=f"{index + 1}-qator miqdori",
            error_field="quantity",
        )
        unit_cost: Decimal = raw["unit_cost"]
        if unit_cost < ZERO:
            raise ValidationError(f"{index + 1}-qator: narx manfiy bo'lishi mumkin emas")
        variant: ProductVariant | None = None
        template: PackTemplate | None = None
        composition: list[dict[str, int]] = []
        variant_id = raw.get("variant_id")
        template_id = raw.get("pack_template_id")
        if (variant_id is None) != (template_id is None):
            raise ValidationError("Variant va pachka tarkibi birga kiritilishi kerak")
        if variant_id is not None:
            variant, template, composition = lock_pack_template_for_use(
                shop,
                product.id,
                variant_id,
                template_id,
            )
        pack_size = sum(line["pairs"] for line in composition) if composition else product.pack_size
        normalised.append(
            {
                "product": product,
                "variant": variant,
                "pack_template": template,
                "composition_snapshot": composition,
                "pack_size": pack_size,
                "quantity": quantity,
                "unit_cost": unit_cost,
            }
        )
    # Lock balances in a stable order to avoid deadlocks (BR-INV-04).
    normalised.sort(
        key=lambda line: (
            str(line["product"].id),
            str(line["variant"].id) if line["variant"] else "",
            str(line["pack_template"].id) if line["pack_template"] else "",
        )
    )
    return normalised


@transaction.atomic
def create_purchase(
    shop: Shop,
    actor: User | None,
    *,
    items: list[dict[str, Any]],
    supplier_id: Any = None,
    update_cost: bool = False,
    note: str = "",
    paid_amount: Any = None,
    payment_method: str = PurchasePayment.Method.CASH,
) -> Purchase:
    lines = _normalise_items(shop, items)
    supplier = _get_supplier(shop, supplier_id) if supplier_id else None
    location = default_location(shop)

    total = sum(
        (
            (line["quantity"] * line["unit_cost"]).quantize(CENT, rounding=ROUND_HALF_UP)
            for line in lines
        ),
        ZERO,
    )
    if paid_amount is None or paid_amount == "":
        paid = total
    else:
        paid = _coerce_decimal(paid_amount, "To'langan summa").quantize(
            CENT,
            rounding=ROUND_HALF_UP,
        )
        if paid < ZERO:
            raise ValidationError("To'langan summa manfiy bo'lishi mumkin emas")
        if paid > total:
            raise OverpaymentRejected(
                "To'lov xarid summasidan katta",
                details={"total_amount": str(total), "paid_amount": str(paid)},
            )
    if paid > ZERO and payment_method not in PurchasePayment.Method.values:
        raise ValidationError("To'lov usuli noto'g'ri")
    if paid < total and supplier is None:
        raise ValidationError(
            "Qarzga xarid uchun yetkazib beruvchi tanlanishi kerak",
            details={"field": "supplier_id"},
        )
    number = next_document_number(shop, "purchase", "P")
    purchase = Purchase.objects.create(
        shop=shop,
        number=number,
        supplier=supplier,
        total_amount=total,
        paid_amount=paid,
        note=note.strip(),
        cost_updated=update_cost,
        created_by=actor,
    )

    for line in lines:
        product: Product = line["product"]
        quantity: Decimal = line["quantity"]
        unit_cost: Decimal = line["unit_cost"]
        PurchaseItem.objects.create(
            purchase=purchase,
            product=product,
            variant=line["variant"],
            pack_template=line["pack_template"],
            product_name=product.name,
            pack_size=line["pack_size"],
            composition_snapshot=line["composition_snapshot"],
            quantity=quantity,
            unit_cost=unit_cost,
        )
        record_movement(
            shop=shop,
            actor=actor,
            product=product,
            location=location,
            quantity_delta=quantity,
            movement_type="purchase",
            variant=line["variant"],
            pack_template=line["pack_template"],
            composition_snapshot=line["composition_snapshot"],
            reference_type="purchase",
            reference_id=purchase.id,
            unit_cost=unit_cost,
            note=note.strip(),
        )
        if update_cost and product.cost_price != unit_cost:
            before = str(product.cost_price)
            product.cost_price = unit_cost
            product.save(update_fields=["cost_price", "updated_at"])
            log_audit(
                shop=shop,
                actor=actor,
                action="product.price_changed",
                entity="product",
                entity_id=product.id,
                before={"cost_price": before},
                after={"cost_price": str(unit_cost)},
            )

    if paid > ZERO:
        PurchasePayment.objects.create(
            shop=shop,
            purchase=purchase,
            operation_id=uuid.uuid4(),
            amount=paid,
            method=payment_method,
            paid_at=timezone.now(),
            created_by=actor,
        )

    log_audit(
        shop=shop,
        actor=actor,
        action="purchase.created",
        entity="purchase",
        entity_id=purchase.id,
        after={
            "number": purchase.number,
            "total_amount": str(purchase.total_amount),
            "paid_amount": str(purchase.paid_amount),
            "outstanding": str(purchase.outstanding),
            "cost_updated": update_cost,
            "supplier_id": str(supplier.id) if supplier else None,
        },
    )
    return purchase


def list_purchases(shop: Shop) -> QuerySet[Purchase]:
    return (
        Purchase.objects.filter(shop=shop)
        .select_related("supplier", "created_by")
        .prefetch_related(
            "items__product",
            "items__variant",
            "items__pack_template",
            "items__pack_template__composition",
            "payments",
        )
        .order_by("-created_at", "-id")
    )


def get_purchase(shop: Shop, purchase_id: Any) -> Purchase:
    try:
        return (
            Purchase.objects.filter(shop=shop)
            .select_related("supplier", "created_by")
            .prefetch_related(
                "items__product",
                "items__variant",
                "items__pack_template",
                "items__pack_template__composition",
                "payments",
            )
            .get(pk=purchase_id)
        )
    except (Purchase.DoesNotExist, ValueError):
        raise NotFound("Xarid topilmadi") from None


def _record_payment_tx(
    shop: Shop,
    actor: User | None,
    purchase_id: Any,
    *,
    operation_id: UUID,
    method: str,
    amount: Decimal,
) -> None:
    pk = _parse_purchase_id(purchase_id)
    purchase = Purchase.objects.select_for_update().filter(shop=shop, pk=pk).first()
    if purchase is None:
        raise NotFound("Xarid topilmadi")
    remaining = purchase.outstanding
    if amount > remaining:
        raise OverpaymentRejected(
            "To'lov qolgan qarzdan katta",
            details={"outstanding": str(remaining), "amount": str(amount)},
        )

    PurchasePayment.objects.create(
        shop=shop,
        purchase=purchase,
        operation_id=operation_id,
        amount=amount,
        method=method,
        paid_at=timezone.now(),
        created_by=actor,
    )
    purchase.paid_amount = (purchase.paid_amount + amount).quantize(CENT)
    purchase.save(update_fields=["paid_amount", "updated_at"])
    log_audit(
        shop=shop,
        actor=actor,
        action="purchase.payment.created",
        entity="purchase",
        entity_id=purchase.id,
        after={
            "purchase_id": str(purchase.id),
            "amount": str(amount),
            "method": method,
            "paid_amount": str(purchase.paid_amount),
            "outstanding": str(purchase.outstanding),
        },
    )


def record_purchase_payment(
    shop: Shop,
    actor: User | None,
    purchase_id: Any,
    *,
    operation_id: Any,
    method: str,
    amount: Any,
) -> tuple[Purchase, bool]:
    """Append a supplier payment idempotently. Returns ``(purchase, dedupe)``."""
    op_id = _coerce_uuid(operation_id, "operation_id")
    if method not in PurchasePayment.Method.values:
        raise ValidationError("To'lov usuli noto'g'ri")
    pay_amount = _coerce_decimal(amount, "To'lov summasi").quantize(
        CENT,
        rounding=ROUND_HALF_UP,
    )
    if pay_amount <= ZERO:
        raise ValidationError("To'lov summasi noldan katta bo'lishi kerak")

    existing = PurchasePayment.objects.filter(shop=shop, operation_id=op_id).first()
    if existing is not None:
        if str(existing.purchase_id) != str(purchase_id):
            raise Conflict(
                "Bu operation_id boshqa xaridda ishlatilgan",
                code="operation_id_conflict",
            )
        return get_purchase(shop, purchase_id), True

    try:
        with transaction.atomic():
            _record_payment_tx(
                shop,
                actor,
                purchase_id,
                operation_id=op_id,
                method=method,
                amount=pay_amount,
            )
    except IntegrityError:
        existing = PurchasePayment.objects.filter(shop=shop, operation_id=op_id).first()
        if existing is None:
            raise
        if str(existing.purchase_id) != str(purchase_id):
            raise Conflict(
                "Bu operation_id boshqa xaridda ishlatilgan",
                code="operation_id_conflict",
            ) from None
        return get_purchase(shop, purchase_id), True

    return get_purchase(shop, purchase_id), False


def payables_total(shop: Shop) -> Decimal:
    totals = Purchase.objects.filter(shop=shop, supplier__isnull=False).aggregate(
        total=Coalesce(
            Sum("total_amount", output_field=MONEY_FIELD),
            Value(ZERO, output_field=MONEY_FIELD),
        ),
        paid=Coalesce(
            Sum("paid_amount", output_field=MONEY_FIELD),
            Value(ZERO, output_field=MONEY_FIELD),
        ),
    )
    return (totals["total"] - totals["paid"]).quantize(CENT)


def supplier_payables(shop: Shop) -> list[dict[str, Any]]:
    """Suppliers with an outstanding purchase balance, largest debt first."""
    rows = (
        Purchase.objects.filter(shop=shop, supplier__isnull=False)
        .values("supplier_id", "supplier__name", "supplier__phone")
        .annotate(
            purchases_count=Count("id"),
            total_purchases=Coalesce(
                Sum("total_amount", output_field=MONEY_FIELD),
                Value(ZERO, output_field=MONEY_FIELD),
            ),
            paid_amount=Coalesce(
                Sum("paid_amount", output_field=MONEY_FIELD),
                Value(ZERO, output_field=MONEY_FIELD),
            ),
        )
    )
    payables: list[dict[str, Any]] = []
    for row in rows:
        outstanding = (row["total_purchases"] - row["paid_amount"]).quantize(CENT)
        if outstanding <= ZERO:
            continue
        payables.append(
            {
                "supplier_id": str(row["supplier_id"]),
                "name": row["supplier__name"],
                "phone": row["supplier__phone"],
                "purchases_count": row["purchases_count"],
                "total_purchases": str(row["total_purchases"].quantize(CENT)),
                "paid_amount": str(row["paid_amount"].quantize(CENT)),
                "outstanding": str(outstanding),
            }
        )
    payables.sort(key=lambda item: (-Decimal(item["outstanding"]), item["name"]))
    return payables
