"""Sale creation, idempotency, listing and receipt payloads.

Contracts: BR-SAL-01..09, BR-PRC-01..07, BR-INV-01..04, BR-MON-01..06.
"""

import logging
import uuid
from datetime import UTC
from decimal import Decimal, InvalidOperation
from typing import Any
from uuid import UUID

from django.contrib.postgres.aggregates import ArrayAgg
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.db.models import (
    Count,
    F,
    Max,
    Prefetch,
    Q,
    QuerySet,
    Sum,
)
from django.utils import timezone

from accounts.permissions import SALE_CUSTOM_PRICE, require_permission
from catalog.models import PackTemplate, Product, ProductVariant
from catalog.services.variants import lock_pack_template_for_use
from core.audit import log_audit
from core.documents import next_document_number
from core.errors import (
    CustomerRequired,
    InsufficientStock,
    NotFound,
    OverpaymentRejected,
    ValidationError,
)
from core.quantities import validate_whole_quantity
from customers.services import get_customer
from inventory.models import StockMovement
from inventory.services.stock import default_location, lock_balance, record_movement
from sales.models import Payment, Sale, SaleItem
from sales.pricing import (
    MAX_MONEY,
    PRICING_MODES,
    ZERO,
    compute_line,
    compute_sale_total,
    parse_discount,
    resolve_price,
    round_money,
)
from sales.services.dates import apply_date_range
from shops.models import Shop

logger = logging.getLogger(__name__)


def _coerce_uuid(value: Any, field: str) -> UUID:
    if isinstance(value, UUID):
        return value
    try:
        return UUID(str(value))
    except (ValueError, AttributeError, TypeError):
        raise ValidationError(f"{field} noto'g'ri") from None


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


def _sale_queryset() -> QuerySet[Sale]:
    return Sale.objects.select_related("customer", "created_by").prefetch_related(
        Prefetch(
            "items",
            queryset=SaleItem.objects.select_related(
                "product",
                "variant",
                "pack_template",
            )
            .prefetch_related("pack_template__composition")
            .order_by("created_at", "id"),
        ),
        Prefetch(
            "payments",
            queryset=Payment.objects.select_related("created_by").order_by("created_at", "id"),
        ),
    )


def get_sale(shop: Shop, sale_id: Any) -> Sale:
    try:
        pk = sale_id if isinstance(sale_id, UUID) else UUID(str(sale_id))
    except (ValueError, AttributeError, TypeError):
        raise NotFound("Sotuv topilmadi") from None
    try:
        return _sale_queryset().get(shop=shop, pk=pk)
    except (Sale.DoesNotExist, ValueError, DjangoValidationError):
        raise NotFound("Sotuv topilmadi") from None


def _prepare_lines(
    shop: Shop,
    actor: Any,
    raw_items: list[dict[str, Any]],
    products: dict[UUID, Product],
) -> list[dict[str, Any]]:
    prepared: list[dict[str, Any]] = []
    ordered_items = sorted(
        enumerate(raw_items),
        key=lambda item: (
            str(item[1].get("product_id", "")),
            str(item[1].get("variant_id", "")),
            str(item[1].get("pack_template_id", "")),
        ),
    )
    for original_index, raw in ordered_items:
        product_id = _coerce_uuid(raw.get("product_id"), "product_id")
        product = products.get(product_id)
        if product is None:
            raise NotFound("Mahsulot topilmadi", details={"product_id": str(product_id)})
        if product.is_archived:
            raise ValidationError(
                "Arxivlangan mahsulotni sotib bo'lmaydi",
                details={"product_id": str(product_id)},
            )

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

        quantity = validate_whole_quantity(
            raw.get("quantity"),
            field="Miqdor",
            error_field="quantity",
        )

        mode = raw.get("pricing_mode") or "retail"
        if mode not in PRICING_MODES:
            raise ValidationError("Narx turi noto'g'ri")

        if mode == "custom":
            # BR-PRC-02: custom pricing is permission-gated server-side.
            require_permission(actor, shop, SALE_CUSTOM_PRICE)

        custom_price_raw = raw.get("custom_price")
        custom_price = (
            _coerce_decimal(custom_price_raw, "custom_price")
            if custom_price_raw is not None and custom_price_raw != ""
            else None
        )
        if custom_price is not None and custom_price < ZERO:
            raise ValidationError("Narx manfiy bo'lishi mumkin emas")
        if custom_price is not None and custom_price > MAX_MONEY:
            raise ValidationError("Narx juda katta")

        unit_price, resolved_mode = resolve_price(product, quantity, mode, custom_price)
        discount = parse_discount(raw.get("discount"))
        totals = compute_line(quantity, unit_price, discount)

        prepared.append(
            {
                "_original_index": original_index,
                "product": product,
                "variant": variant,
                "pack_template": template,
                "pack_size": (
                    sum(line["pairs"] for line in composition) if composition else product.pack_size
                ),
                "composition_snapshot": composition,
                "quantity": quantity,
                "unit_price": unit_price,
                "resolved_mode": resolved_mode,
                "gross_amount": totals.gross_amount,
                "discount_type": totals.discount_type,
                "discount_value": totals.discount_value,
                "discount_amount": totals.discount_amount,
                "line_total": totals.line_total,
            }
        )
    prepared.sort(key=lambda line: line["_original_index"])
    for line in prepared:
        del line["_original_index"]
    return prepared


def _parse_payments(
    raw_payments: list[dict[str, Any]],
    total_amount: Decimal,
    customer: Any,
) -> list[tuple[str, Decimal]]:
    parsed: list[tuple[str, Decimal]] = []
    paid_total = ZERO
    for raw in raw_payments:
        method = raw.get("method")
        if method not in Payment.Method.values:
            raise ValidationError("To'lov usuli noto'g'ri")
        amount = _coerce_decimal(raw.get("amount"), "To'lov summasi")
        amount = round_money(amount)
        if amount <= ZERO:
            raise ValidationError("To'lov summasi noldan katta bo'lishi kerak")
        if amount > MAX_MONEY:
            raise ValidationError("To'lov summasi juda katta")
        parsed.append((method, amount))
        paid_total += amount

    paid_total = round_money(paid_total)
    if paid_total > total_amount:
        raise OverpaymentRejected(
            "To'lov sotuv summasidan katta",
            details={"total_amount": str(total_amount), "paid_amount": str(paid_total)},
        )
    if total_amount > paid_total and customer is None:
        # BR-SAL-03: debt sales require a customer.
        raise CustomerRequired(
            details={
                "total_amount": str(total_amount),
                "paid_amount": str(paid_total),
                "outstanding": str(total_amount - paid_total),
            }
        )
    return parsed


def _create_sale_tx(
    shop: Shop,
    actor: Any,
    *,
    operation_id: UUID,
    items: list[dict[str, Any]],
    customer_id: Any,
    sale_type: str,
    note: str,
    sale_discount: Any,
    payments: list[dict[str, Any]],
) -> UUID:
    if sale_type not in Sale.SaleType.values:
        raise ValidationError("Sotuv turi noto'g'ri")
    clean_note = (note or "").strip()
    if len(clean_note) > 1000:
        raise ValidationError("Izoh juda uzun")
    if not items:
        raise ValidationError("Sotuvda kamida bitta qator bo'lishi kerak")

    customer = None
    if customer_id is not None:
        customer = get_customer(shop, customer_id)
        if customer.is_archived:
            raise ValidationError(
                "Arxivlangan mijoz bilan sotuv yaratib bo'lmaydi",
                details={"field": "customer_id"},
            )

    product_ids = {_coerce_uuid(raw.get("product_id"), "product_id") for raw in items}
    products = {
        product.id: product
        for product in Product.objects.filter(shop=shop, id__in=product_ids).prefetch_related(
            "price_tiers"
        )
    }
    prepared = _prepare_lines(shop, actor, items, products)

    sale_totals = compute_sale_total(
        [line["line_total"] for line in prepared],
        parse_discount(sale_discount),
    )
    line_discount_total = round_money(sum((line["discount_amount"] for line in prepared), ZERO))
    parsed_payments = _parse_payments(payments, sale_totals.total_amount, customer)

    sale = Sale.objects.create(
        shop=shop,
        customer=customer,
        number=next_document_number(shop, "sale", "S"),
        operation_id=operation_id,
        sale_type=sale_type,
        status=Sale.Status.COMPLETED,
        subtotal=sale_totals.subtotal,
        line_discount_amount=line_discount_total,
        sale_discount_type=sale_totals.discount_type,
        sale_discount_value=sale_totals.discount_value,
        sale_discount_amount=sale_totals.sale_discount_amount,
        total_amount=sale_totals.total_amount,
        paid_amount=round_money(sum((amount for _, amount in parsed_payments), ZERO)),
        refunded_amount=ZERO,
        note=clean_note,
        created_by=actor,
    )

    for line in prepared:
        product = line["product"]
        SaleItem.objects.create(
            sale=sale,
            product=product,
            variant=line["variant"],
            pack_template=line["pack_template"],
            product_name=product.name,
            unit_name="pachka",
            pack_size=line["pack_size"],
            composition_snapshot=line["composition_snapshot"],
            quantity=line["quantity"],
            unit_price=line["unit_price"],
            unit_cost=product.cost_price,
            pricing_mode=line["resolved_mode"],
            gross_amount=line["gross_amount"],
            discount_type=line["discount_type"],
            discount_value=line["discount_value"],
            discount_amount=line["discount_amount"],
            line_total=line["line_total"],
            returned_quantity=ZERO,
        )

    # BR-INV-04: lock product/variant/template balances in a stable order and
    # aggregate duplicate lines so concurrent sales cannot oversell.
    location = default_location(shop)
    required: dict[tuple[UUID, UUID | None, UUID | None], Decimal] = {}
    identities: dict[
        tuple[UUID, UUID | None, UUID | None],
        tuple[ProductVariant | None, PackTemplate | None],
    ] = {}
    for line in prepared:
        key = (
            line["product"].id,
            line["variant"].id if line["variant"] else None,
            line["pack_template"].id if line["pack_template"] else None,
        )
        required[key] = required.get(key, ZERO) + line["quantity"]
        identities[key] = (line["variant"], line["pack_template"])
    for key in sorted(
        required,
        key=lambda identity: (
            str(identity[0]),
            str(identity[1] or ""),
            str(identity[2] or ""),
        ),
    ):
        product_id, variant_id, template_id = key
        product = products[product_id]
        variant, template = identities[key]
        balance = lock_balance(
            shop,
            location,
            product,
            variant=variant,
            pack_template=template,
        )
        if balance.quantity < required[key]:
            details = {
                "product_id": str(product_id),
                "requested": str(required[key]),
                "available": str(balance.quantity),
            }
            if variant_id is not None:
                details.update(
                    {
                        "variant_id": str(variant_id),
                        "pack_template_id": str(template_id),
                    }
                )
            raise InsufficientStock(details=details)

    for line in prepared:
        product = line["product"]
        record_movement(
            shop=shop,
            actor=actor,
            product=product,
            location=location,
            quantity_delta=-line["quantity"],
            movement_type=StockMovement.MovementType.SALE,
            variant=line["variant"],
            pack_template=line["pack_template"],
            composition_snapshot=line["composition_snapshot"],
            reference_type="sale",
            reference_id=sale.id,
            unit_cost=product.cost_price,
        )

    paid_at = timezone.now()
    for method, amount in parsed_payments:
        Payment.objects.create(
            shop=shop,
            sale=sale,
            operation_id=uuid.uuid4(),
            amount=amount,
            method=method,
            paid_at=paid_at,
            created_by=actor,
        )

    log_audit(
        shop=shop,
        actor=actor,
        action="sale.created",
        entity="sale",
        entity_id=sale.id,
        after={
            "number": sale.number,
            "total_amount": str(sale.total_amount),
            "paid_amount": str(sale.paid_amount),
            "customer_id": str(customer.id) if customer else None,
            "items": len(prepared),
        },
    )

    if line_discount_total > ZERO or sale_totals.sale_discount_amount > ZERO:
        log_audit(
            shop=shop,
            actor=actor,
            action="sale.discount_applied",
            entity="sale",
            entity_id=sale.id,
            after={
                "line_discount_amount": str(line_discount_total),
                "sale_discount_amount": str(sale_totals.sale_discount_amount),
            },
        )

    # BR-PRC-05: selling below cost is allowed but audited with actor/product/delta.
    for line in prepared:
        product = line["product"]
        cost_total = round_money(product.cost_price * line["quantity"])
        if line["line_total"] < cost_total:
            log_audit(
                shop=shop,
                actor=actor,
                action="sale.below_cost",
                entity="product",
                entity_id=product.id,
                after={
                    "sale_id": str(sale.id),
                    "product_name": product.name,
                    "unit_price": str(line["unit_price"]),
                    "unit_cost": str(product.cost_price),
                    "delta": str(cost_total - line["line_total"]),
                },
            )

    if customer is not None and customer.telegram_id is not None:
        # Receipt delivery is best-effort and only after the sale commits.
        from notifications.tasks import enqueue_sale_receipt

        sale_id = sale.id
        transaction.on_commit(lambda: enqueue_sale_receipt(str(sale_id)))

    return sale.id


def create_sale(
    shop: Shop,
    actor: Any,
    *,
    operation_id: Any,
    items: list[dict[str, Any]],
    customer_id: Any = None,
    sale_type: str = Sale.SaleType.RETAIL,
    note: str = "",
    sale_discount: Any = None,
    payments: list[dict[str, Any]] | None = None,
) -> tuple[Sale, bool]:
    """Create a sale idempotently. Returns ``(sale, dedupe)`` (BR-SAL-02)."""
    op_id = _coerce_uuid(operation_id, "operation_id")
    existing = Sale.objects.filter(shop=shop, operation_id=op_id).first()
    if existing is not None:
        return get_sale(shop, existing.pk), True

    try:
        with transaction.atomic():
            sale_id = _create_sale_tx(
                shop,
                actor,
                operation_id=op_id,
                items=items,
                customer_id=customer_id,
                sale_type=sale_type,
                note=note,
                sale_discount=sale_discount,
                payments=list(payments or []),
            )
    except IntegrityError:
        # Concurrent retry of the same operation_id: the other request won.
        existing = Sale.objects.filter(shop=shop, operation_id=op_id).first()
        if existing is None:
            raise
        return get_sale(shop, existing.pk), True

    return get_sale(shop, sale_id), False


def list_sales(
    shop: Shop,
    *,
    date_from: str | None = None,
    date_to: str | None = None,
    customer_id: Any = None,
    status: str | None = None,
    q: str | None = None,
) -> QuerySet[Sale]:
    queryset = Sale.objects.filter(shop=shop).select_related("customer")
    queryset = apply_date_range(queryset, "created_at", date_from, date_to)
    if customer_id is not None and str(customer_id).strip():
        queryset = queryset.filter(customer_id=_coerce_uuid(customer_id, "customer_id"))
    if status:
        if status not in Sale.Status.values:
            raise ValidationError("Sotuv holati noto'g'ri")
        queryset = queryset.filter(status=status)
    if q and q.strip():
        needle = q.strip()
        queryset = queryset.filter(
            Q(number__icontains=needle)
            | Q(customer__name__icontains=needle)
            | Q(customer__phone__icontains=needle)
        )
    return queryset.order_by("-created_at", "-id")


def list_sales_by_customer(
    shop: Shop,
    *,
    date_from: str | None = None,
    date_to: str | None = None,
    status: str | None = None,
    q: str | None = None,
) -> QuerySet[Any]:
    """One summary row per customer for the filtered sales, newest purchase first.

    Sales without a customer are grouped into one ``Chakana mijoz`` row. Each
    registered customer therefore appears once, with totals accumulated across all
    their matching sales rather than one row per sale.
    """
    filtered = list_sales(
        shop,
        date_from=date_from,
        date_to=date_to,
        status=status,
        q=q,
    ).order_by()
    return (
        filtered.values(
            "customer_id",
            customer_name=F("customer__name"),
            customer_phone=F("customer__phone"),
        )
        .annotate(
            sales_count=Count("id"),
            total_sales=Sum("total_amount"),
            paid_sales=Sum("paid_amount"),
            refunded_sales=Sum("refunded_amount"),
            last_sale_at=Max("created_at"),
            sale_ids=ArrayAgg("id", order_by=["-created_at", "-id"]),
        )
        .order_by("-last_sale_at", "customer_id")
    )


def _iso_utc(value: Any) -> str:
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


def build_receipt(shop: Shop, sale: Sale) -> dict[str, Any]:
    """Printable internal (non-fiscal) receipt payload from stored snapshots."""
    customer = sale.customer
    cashier = sale.created_by.get_full_name() if sale.created_by else ""
    return {
        "shop": {"name": shop.name},
        "number": sale.number,
        "status": sale.status,
        "sale_type": sale.sale_type,
        "created_at": _iso_utc(sale.created_at),
        "customer": (
            {"id": str(customer.id), "name": customer.name, "phone": customer.phone}
            if customer
            else None
        ),
        "cashier": cashier or None,
        "items": [
            {
                "product_name": item.product_name,
                "variant_color": item.variant.color if item.variant else None,
                "pack_template_name": item.pack_template.name if item.pack_template else None,
                "unit_name": item.unit_name,
                "pack_size": item.pack_size,
                "composition": item.composition_snapshot,
                "quantity": str(item.quantity),
                "unit_price": str(item.unit_price),
                "pricing_mode": item.pricing_mode,
                "discount_amount": str(item.discount_amount),
                "line_total": str(item.line_total),
            }
            for item in sale.items.all()
        ],
        "subtotal": str(sale.subtotal),
        "line_discount_amount": str(sale.line_discount_amount),
        "sale_discount_type": sale.sale_discount_type,
        "sale_discount_value": str(sale.sale_discount_value),
        "sale_discount_amount": str(sale.sale_discount_amount),
        "total_amount": str(sale.total_amount),
        "paid_amount": str(sale.paid_amount),
        "refunded_amount": str(sale.refunded_amount),
        "outstanding": str(sale.outstanding),
        "payments": [
            {
                "id": str(payment.id),
                "method": payment.method,
                "amount": str(payment.amount),
                "paid_at": _iso_utc(payment.paid_at),
                "is_reversal": payment.is_reversal,
                "reversal_of_id": (str(payment.reversal_of_id) if payment.reversal_of_id else None),
            }
            for payment in sale.payments.all()
        ],
        "note": sale.note,
        "footer": "Ichki kvitansiya (fiskal emas)",
    }
