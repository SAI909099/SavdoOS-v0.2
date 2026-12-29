"""Payment creation, idempotency and append-only reversals (BR-PAY-01..08)."""

import uuid
from typing import Any
from uuid import UUID

from django.db import IntegrityError, transaction
from django.db.models import QuerySet
from django.utils import timezone

from accounts.permissions import PAYMENT_REVERSE, require_permission
from core.audit import log_audit
from core.errors import Conflict, NotFound, OverpaymentRejected, ValidationError
from sales.models import Payment, Sale
from sales.pricing import ZERO, round_money
from sales.services.dates import apply_date_range
from sales.services.sales import _coerce_decimal, _coerce_uuid, get_sale
from shops.models import Shop


def _parse_id(value: Any, message: str) -> UUID:
    if isinstance(value, UUID):
        return value
    try:
        return UUID(str(value))
    except (ValueError, AttributeError, TypeError):
        raise NotFound(message) from None


def _lock_sale(shop: Shop, sale_id: Any) -> Sale:
    pk = _parse_id(sale_id, "Sotuv topilmadi")
    sale = Sale.objects.select_for_update().filter(shop=shop, pk=pk).first()
    if sale is None:
        raise NotFound("Sotuv topilmadi")
    return sale


def _add_payment_tx(
    shop: Shop,
    actor: Any,
    sale_id: Any,
    *,
    operation_id: UUID,
    method: str,
    amount: Any,
) -> UUID:
    if method not in Payment.Method.values:
        raise ValidationError("To'lov usuli noto'g'ri")
    pay_amount = round_money(_coerce_decimal(amount, "To'lov summasi"))
    if pay_amount <= ZERO:
        raise ValidationError("To'lov summasi noldan katta bo'lishi kerak")

    sale = _lock_sale(shop, sale_id)
    if sale.status == Sale.Status.RETURNED:
        raise Conflict(
            "Qaytarilgan sotuvga to'lov qo'shib bo'lmaydi",
            code="sale_closed",
        )

    outstanding = sale.outstanding
    if pay_amount > outstanding:
        raise OverpaymentRejected(
            details={"outstanding": str(outstanding), "amount": str(pay_amount)},
        )

    old_paid = sale.paid_amount
    payment = Payment.objects.create(
        shop=shop,
        sale=sale,
        operation_id=operation_id,
        amount=pay_amount,
        method=method,
        paid_at=timezone.now(),
        created_by=actor,
    )
    sale.paid_amount = round_money(old_paid + pay_amount)
    sale.save(update_fields=["paid_amount", "updated_at"])
    log_audit(
        shop=shop,
        actor=actor,
        action="payment.created",
        entity="payment",
        entity_id=payment.id,
        after={
            "sale_id": str(sale.id),
            "amount": str(pay_amount),
            "method": method,
            "paid_amount": str(sale.paid_amount),
            "outstanding": str(sale.outstanding),
        },
    )
    return payment.id


def add_payment(
    shop: Shop,
    actor: Any,
    sale_id: Any,
    *,
    operation_id: Any,
    method: str,
    amount: Any,
) -> tuple[Sale, bool]:
    """Append a payment to a sale idempotently. Returns ``(sale, dedupe)``."""
    op_id = _coerce_uuid(operation_id, "operation_id")
    existing = Payment.objects.filter(shop=shop, operation_id=op_id).first()
    if existing is not None:
        if str(existing.sale_id) != str(sale_id):
            raise Conflict(
                "Bu operation_id boshqa sotuvda ishlatilgan",
                code="operation_id_conflict",
            )
        return get_sale(shop, sale_id), True

    try:
        with transaction.atomic():
            _add_payment_tx(
                shop,
                actor,
                sale_id,
                operation_id=op_id,
                method=method,
                amount=amount,
            )
    except IntegrityError:
        existing = Payment.objects.filter(shop=shop, operation_id=op_id).first()
        if existing is None:
            raise
        if str(existing.sale_id) != str(sale_id):
            raise Conflict(
                "Bu operation_id boshqa sotuvda ishlatilgan",
                code="operation_id_conflict",
            ) from None
        return get_sale(shop, sale_id), True

    return get_sale(shop, sale_id), False


def reverse_payment(
    shop: Shop,
    actor: Any,
    payment_id: Any,
    *,
    reason: str,
) -> Payment:
    """Create a reversing payment row; never edit or delete the original (BR-PAY-04)."""
    require_permission(actor, shop, PAYMENT_REVERSE)
    clean_reason = (reason or "").strip()
    if not clean_reason:
        raise ValidationError(
            "Bekor qilish sababi kiritilishi kerak",
            details={"field": "reason"},
        )
    if len(clean_reason) > 300:
        raise ValidationError("Sabab juda uzun", details={"field": "reason"})

    pk = _parse_id(payment_id, "To'lov topilmadi")
    with transaction.atomic():
        payment = Payment.objects.select_for_update().filter(shop=shop, pk=pk).first()
        if payment is None:
            raise NotFound("To'lov topilmadi")
        if payment.reversal_of_id is not None:
            raise Conflict(
                "Bekor qilish yozuvini qayta bekor qilib bo'lmaydi",
                code="reversal_not_allowed",
            )
        if Payment.objects.filter(reversal_of=payment).exists():
            raise Conflict(
                "Bu to'lov allaqachon bekor qilingan",
                code="payment_already_reversed",
            )

        sale = _lock_sale(shop, payment.sale_id)
        old_paid = sale.paid_amount
        new_paid = round_money(old_paid - payment.amount)
        if new_paid < ZERO or new_paid < sale.refunded_amount:
            raise Conflict(
                "To'lovni bekor qilish balansni manfiyga olib keladi",
                code="reversal_rejected",
            )

        reversal = Payment.objects.create(
            shop=shop,
            sale=sale,
            operation_id=uuid.uuid4(),
            amount=payment.amount,
            method=payment.method,
            reversal_of=payment,
            reason=clean_reason,
            paid_at=timezone.now(),
            created_by=actor,
        )
        sale.paid_amount = new_paid
        sale.save(update_fields=["paid_amount", "updated_at"])
        log_audit(
            shop=shop,
            actor=actor,
            action="payment.reversed",
            entity="payment",
            entity_id=payment.id,
            before={"paid_amount": str(old_paid), "payment_id": str(payment.id)},
            after={
                "paid_amount": str(new_paid),
                "reversal_id": str(reversal.id),
                "reason": clean_reason,
                "outstanding": str(sale.outstanding),
            },
        )
        return Payment.objects.select_related("sale", "created_by").get(pk=reversal.pk)


def list_payments(
    shop: Shop,
    *,
    method: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    sale_id: Any = None,
    customer_id: Any = None,
) -> QuerySet[Payment]:
    queryset = Payment.objects.filter(shop=shop).select_related(
        "sale",
        "sale__customer",
        "created_by",
    )
    queryset = apply_date_range(queryset, "paid_at", date_from, date_to)
    if method:
        if method not in Payment.Method.values:
            raise ValidationError("To'lov usuli noto'g'ri")
        queryset = queryset.filter(method=method)
    if sale_id is not None and str(sale_id).strip():
        queryset = queryset.filter(sale_id=_coerce_uuid(sale_id, "sale_id"))
    if customer_id is not None:
        queryset = queryset.filter(sale__customer_id=customer_id)
    return queryset.order_by("-created_at", "-id")
