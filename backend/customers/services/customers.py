"""Customer services: profile CRUD, phone normalisation and derived debt."""

import re
from decimal import Decimal
from typing import Any
from uuid import UUID

from django.db import transaction
from django.db.models import Count, Q, QuerySet, Sum
from django.db.models.functions import Coalesce
from django.utils import timezone

from core.audit import log_audit
from core.errors import Conflict, NotFound, ValidationError
from customers.models import Customer
from shops.models import Shop

ZERO = Decimal("0")
MONEY = Decimal("0.01")
PHONE_RE = re.compile(r"^\d{9}$")


def normalize_phone(raw: str | None) -> str:
    """Normalise an Uzbek number to ``+998XXXXXXXXX`` (BR-CUS-01).

    Accepts ``+998 90 123 45 67``, ``998901234567``, ``0901234567`` and
    ``901234567``. Anything else is rejected, never silently stored.
    """
    if raw is None or not str(raw).strip():
        raise ValidationError("Telefon raqam kiritilishi kerak", details={"field": "phone"})
    digits = re.sub(r"\D", "", str(raw).strip())
    if digits.startswith("998") and len(digits) == 12:
        local = digits[3:]
    elif len(digits) == 10 and digits.startswith("0"):
        local = digits[1:]
    elif len(digits) == 9:
        local = digits
    else:
        raise ValidationError(
            "Telefon raqami noto'g'ri (masalan: +998901234567)",
            details={"field": "phone"},
        )
    if not PHONE_RE.match(local):
        raise ValidationError(
            "Telefon raqami noto'g'ri (masalan: +998901234567)",
            details={"field": "phone"},
        )
    return f"+998{local}"


def _validate_name(name: str | None) -> str:
    clean = (name or "").strip()
    if not clean:
        raise ValidationError("Mijoz ismi kiritilishi kerak", details={"field": "name"})
    if len(clean) > 150:
        raise ValidationError("Mijoz ismi juda uzun", details={"field": "name"})
    return clean


def _validate_note(note: str | None) -> str:
    clean = (note or "").strip()
    if len(clean) > 2000:
        raise ValidationError("Izoh juda uzun", details={"field": "note"})
    return clean


def _parse_id(value: Any) -> Any:
    if isinstance(value, UUID):
        return value
    try:
        return UUID(str(value))
    except (ValueError, AttributeError, TypeError):
        raise NotFound("Mijoz topilmadi") from None


def get_customer(shop: Shop, customer_id: Any) -> Customer:
    try:
        return Customer.objects.get(shop=shop, pk=_parse_id(customer_id))
    except Customer.DoesNotExist:
        raise NotFound("Mijoz topilmadi") from None


def _assert_phone_unique(
    shop: Shop,
    phone: str,
    *,
    exclude_id: Any = None,
) -> None:
    qs = Customer.objects.filter(shop=shop, phone=phone)
    if exclude_id is not None:
        qs = qs.exclude(pk=exclude_id)
    if qs.exists():
        raise Conflict(
            "Bu telefon raqamli mijoz allaqachon mavjud",
            code="customer_phone_exists",
        )


@transaction.atomic
def create_customer(
    shop: Shop,
    actor: Any,
    *,
    name: str,
    phone: str,
    note: str = "",
) -> Customer:
    clean_name = _validate_name(name)
    clean_phone = normalize_phone(phone)
    clean_note = _validate_note(note)
    _assert_phone_unique(shop, clean_phone)

    customer = Customer.objects.create(
        shop=shop,
        name=clean_name,
        phone=clean_phone,
        note=clean_note,
    )
    log_audit(
        shop=shop,
        actor=actor,
        action="customer.created",
        entity="customer",
        entity_id=customer.id,
        after={"name": customer.name, "phone": customer.phone},
    )
    return customer


def _clean_telegram_username(raw: str | None) -> str:
    return (raw or "").strip().lstrip("@")[:64]


@transaction.atomic
def link_telegram_customer(
    shop: Shop,
    *,
    telegram_id: int,
    telegram_username: str = "",
    name: str = "",
    phone: str | None = None,
) -> tuple[Customer, bool]:
    """Create or link the Customer for a Telegram user of the customer bot.

    A Start without a phone creates a customer with a blank phone so the shop sees
    them immediately. When contact is shared, ``phone`` links an existing customer
    with that normalised phone (and archives an empty, sale-less placeholder) instead
    of creating a duplicate. Returns ``(customer, created)``.
    """
    from sales.models import Sale

    if isinstance(telegram_id, bool) or not isinstance(telegram_id, int) or telegram_id <= 0:
        raise ValidationError("Telegram foydalanuvchi ID noto'g'ri")
    clean_username = _clean_telegram_username(telegram_username)
    clean_name = _validate_name(name or clean_username or "Telegram mijoz")
    clean_phone: str | None = None
    if phone is not None and str(phone).strip():
        clean_phone = normalize_phone(phone)

    by_telegram = Customer.objects.filter(shop=shop, telegram_id=telegram_id).first()
    phone_owner = (
        Customer.objects.filter(shop=shop, phone=clean_phone).first() if clean_phone else None
    )
    now = timezone.now()

    def _link(customer: Customer) -> Customer:
        updates: list[str] = []
        if customer.telegram_id != telegram_id:
            customer.telegram_id = telegram_id
            updates.append("telegram_id")
        if clean_username and customer.telegram_username != clean_username:
            customer.telegram_username = clean_username
            updates.append("telegram_username")
        if customer.telegram_linked_at is None:
            customer.telegram_linked_at = now
            updates.append("telegram_linked_at")
        if clean_phone and customer.phone != clean_phone:
            customer.phone = clean_phone
            updates.append("phone")
        if updates:
            updates.append("updated_at")
            customer.save(update_fields=updates)
            log_audit(
                shop=shop,
                actor=None,
                action="customer.telegram_linked",
                entity="customer",
                entity_id=customer.id,
                after={
                    "telegram_id": telegram_id,
                    "telegram_username": customer.telegram_username,
                    "phone": customer.phone or None,
                },
            )
        return customer

    if by_telegram is not None:
        if clean_phone and phone_owner is not None and phone_owner.pk != by_telegram.pk:
            if phone_owner.is_archived:
                raise Conflict(
                    "Bu telefon raqam arxivlangan mijozga tegishli",
                    code="customer_archived",
                )
            if phone_owner.telegram_id not in (None, telegram_id):
                raise Conflict(
                    "Bu telefon raqam boshqa Telegram hisobiga ulangan",
                    code="customer_telegram_taken",
                )
            # A Start-created placeholder without sales is replaced by the real
            # customer that already owns the shared phone.
            if Sale.objects.filter(shop=shop, customer=by_telegram).exists():
                raise Conflict(
                    "Bu telefon raqam boshqa mijozda saqlangan. Do'konga murojaat qiling.",
                    code="customer_phone_exists",
                )
            placeholder_id = by_telegram.id
            by_telegram.is_archived = True
            by_telegram.telegram_id = None
            by_telegram.telegram_username = ""
            by_telegram.telegram_linked_at = None
            by_telegram.note = (f"{by_telegram.note} Telegram orqali birlashtirildi".strip())[:2000]
            by_telegram.save(
                update_fields=[
                    "is_archived",
                    "telegram_id",
                    "telegram_username",
                    "telegram_linked_at",
                    "note",
                    "updated_at",
                ]
            )
            linked = _link(phone_owner)
            log_audit(
                shop=shop,
                actor=None,
                action="customer.telegram_merged",
                entity="customer",
                entity_id=linked.id,
                after={
                    "telegram_id": telegram_id,
                    "placeholder_customer_id": str(placeholder_id),
                },
            )
            return linked, False
        return _link(by_telegram), False

    if phone_owner is not None:
        if phone_owner.is_archived:
            raise Conflict(
                "Bu telefon raqam arxivlangan mijozga tegishli",
                code="customer_archived",
            )
        if phone_owner.telegram_id not in (None, telegram_id):
            raise Conflict(
                "Bu telefon raqam boshqa Telegram hisobiga ulangan",
                code="customer_telegram_taken",
            )
        return _link(phone_owner), False

    customer = Customer.objects.create(
        shop=shop,
        name=clean_name,
        phone=clean_phone or "",
        telegram_id=telegram_id,
        telegram_username=clean_username,
        telegram_linked_at=now,
    )
    log_audit(
        shop=shop,
        actor=None,
        action="customer.telegram_linked",
        entity="customer",
        entity_id=customer.id,
        after={
            "telegram_id": telegram_id,
            "telegram_username": clean_username,
            "phone": clean_phone,
        },
    )
    return customer, True


@transaction.atomic
def update_customer(
    shop: Shop,
    actor: Any,
    customer_id: Any,
    *,
    data: dict[str, Any],
) -> Customer:
    customer = get_customer(shop, customer_id)
    before: dict[str, Any] = {}
    after: dict[str, Any] = {}

    if "name" in data:
        clean_name = _validate_name(data["name"])
        if clean_name != customer.name:
            before["name"] = customer.name
            after["name"] = clean_name
            customer.name = clean_name

    if "phone" in data:
        clean_phone = normalize_phone(data["phone"])
        if clean_phone != customer.phone:
            _assert_phone_unique(shop, clean_phone, exclude_id=customer.pk)
            before["phone"] = customer.phone
            after["phone"] = clean_phone
            customer.phone = clean_phone

    if "note" in data:
        clean_note = _validate_note(data["note"])
        if clean_note != customer.note:
            customer.note = clean_note
            after["note_changed"] = True

    if "is_archived" in data:
        archived = bool(data["is_archived"])
        if archived != customer.is_archived:
            customer.is_archived = archived
            before["is_archived"] = not archived
            after["is_archived"] = archived

    if after:
        customer.save()
        action = "customer.updated"
        if "is_archived" in after:
            action = "customer.archived" if after["is_archived"] else "customer.unarchived"
        log_audit(
            shop=shop,
            actor=actor,
            action=action,
            entity="customer",
            entity_id=customer.id,
            before=before or None,
            after=after,
        )
    return customer


@transaction.atomic
def set_customer_archived(
    shop: Shop,
    actor: Any,
    customer_id: Any,
    *,
    archived: bool,
) -> Customer:
    return update_customer(shop, actor, customer_id, data={"is_archived": archived})


def list_customers(
    shop: Shop,
    *,
    q: str | None = None,
    include_archived: bool = False,
) -> QuerySet[Customer]:
    qs = Customer.objects.filter(shop=shop)
    if not include_archived:
        qs = qs.filter(is_archived=False)
    if q and q.strip():
        needle = q.strip().lstrip("@")
        qs = qs.filter(
            Q(name__icontains=needle)
            | Q(phone__icontains=needle)
            | Q(telegram_username__icontains=needle)
        )
    return qs.order_by("name", "id")


def list_debtors(shop: Shop) -> list[dict[str, Any]]:
    """Customers with a positive all-time balance, highest debt first.

    Outstanding is the sum across every sale for the customer, so repeat credit
    purchases accumulate (``total_amount - paid_amount - refunded_amount``).
    The sales-page date filter never narrows this list.
    """
    from sales.models import Sale

    rows = (
        Sale.objects.filter(shop=shop, customer_id__isnull=False)
        .values(
            "customer_id",
            "customer__name",
            "customer__phone",
            "customer__is_archived",
        )
        .annotate(
            sales_count=Count("id"),
            total_sales=Coalesce(Sum("total_amount"), ZERO),
            paid_amount=Coalesce(Sum("paid_amount"), ZERO),
            refunded_amount=Coalesce(Sum("refunded_amount"), ZERO),
        )
    )
    debtors: list[dict[str, Any]] = []
    for row in rows:
        outstanding = (row["total_sales"] - row["paid_amount"] - row["refunded_amount"]).quantize(
            MONEY
        )
        if outstanding <= ZERO:
            continue
        debtors.append(
            {
                "customer_id": row["customer_id"],
                "name": row["customer__name"],
                "phone": row["customer__phone"],
                "sales_count": row["sales_count"],
                "outstanding": outstanding,
                "is_archived": row["customer__is_archived"],
            }
        )
    debtors.sort(key=lambda item: (-item["outstanding"], item["name"]))
    return debtors


def customer_balance(shop: Shop, customer_id: Any) -> dict[str, Any]:
    """Derived balance breakdown; never stored as an editable number (BR-CUS-02)."""
    from sales.models import Sale

    customer = get_customer(shop, customer_id)
    aggregate = Sale.objects.filter(shop=shop, customer=customer).aggregate(
        sales_count=Count("id"),
        total_sales=Coalesce(Sum("total_amount"), ZERO),
        paid_amount=Coalesce(Sum("paid_amount"), ZERO),
        refunded_amount=Coalesce(Sum("refunded_amount"), ZERO),
    )
    total_sales = aggregate["total_sales"].quantize(MONEY)
    paid_amount = aggregate["paid_amount"].quantize(MONEY)
    refunded_amount = aggregate["refunded_amount"].quantize(MONEY)
    outstanding = total_sales - paid_amount - refunded_amount
    if outstanding < ZERO:
        outstanding = ZERO
    outstanding = outstanding.quantize(MONEY)
    return {
        "customer_id": str(customer.id),
        "sales_count": aggregate["sales_count"],
        "total_sales": total_sales,
        "paid_amount": paid_amount,
        "refunded_amount": refunded_amount,
        "outstanding": outstanding,
    }
