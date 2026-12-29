"""Customer-facing Telegram receipt rendering.

Content comes from ``sales.services.build_receipt`` (stored sale snapshots), so the
bot receipt always matches the internal printable receipt. The message is rendered
as Telegram HTML (bold headings, total and separators) without cashier/fiscal
footer metadata that is irrelevant to the buyer.
"""

from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from html import escape

from django.utils import timezone

from sales.models import Sale
from sales.services import build_receipt

PAYMENT_METHODS = {"cash": "Naqd", "card": "Karta"}
PAYMENT_EMOJI = {"cash": "💵", "card": "💳"}
MAX_MESSAGE_LENGTH = 4096
SEPARATOR = "━━━━━━━━━━━━━━━━━━"
THANKS = "🙏 <b>Xaridingiz uchun rahmat!</b>"
MAX_NOTE_LENGTH = 500


def _esc(raw: object) -> str:
    return escape(str(raw), quote=False)


def _money(raw: object) -> str:
    try:
        value = Decimal(str(raw))
    except (InvalidOperation, TypeError, ValueError):
        return f"{raw} so'm"
    if value == value.to_integral_value():
        formatted = f"{int(value):,}".replace(",", " ")
    else:
        formatted = f"{value:,.2f}".replace(",", " ")
    return f"{formatted} so'm"


def _quantity(raw: object) -> str:
    try:
        value = Decimal(str(raw))
    except (InvalidOperation, TypeError, ValueError):
        return str(raw)
    if value == value.to_integral_value():
        return str(int(value))
    return format(value.normalize(), "f")


def _piece_count(quantity: object, pack_size: object) -> str:
    try:
        pieces = Decimal(str(quantity)) * Decimal(str(pack_size))
    except (InvalidOperation, TypeError, ValueError):
        return _quantity(quantity)
    return _quantity(pieces)


def _date(raw: str) -> str:
    try:
        value = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return raw
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return timezone.localtime(value).strftime("%d.%m.%Y %H:%M")


def _fit_lines(lines: list[str]) -> str:
    """Join complete HTML lines within Telegram's limit (never cut a tag)."""
    budget = MAX_MESSAGE_LENGTH - 4  # room for the trailing ellipsis line
    kept: list[str] = []
    used = 0
    truncated = False
    for line in lines:
        extra = len(line) + (1 if kept else 0)
        if used + extra > budget:
            truncated = True
            break
        kept.append(line)
        used += extra
    if truncated:
        kept.append("…")
    return "\n".join(kept)


def format_receipt_text(sale: Sale) -> str:
    """Render a sale as a designed Uzbek receipt message (Telegram HTML)."""
    receipt = build_receipt(sale.shop, sale)
    customer = receipt["customer"]
    customer_name = customer["name"] if customer else "Chakana mijoz"

    lines: list[str] = [
        f"🏪 <b>{_esc(receipt['shop']['name'])}</b>",
        f"🧾 Chek: <code>{_esc(receipt['number'])}</code>",
        f"📅 {_esc(_date(receipt['created_at']))}",
        f"👤 Mijoz: {_esc(customer_name)}",
        "",
        SEPARATOR,
        "🛒 <b>Mahsulotlar</b>",
        "",
    ]

    for item in receipt["items"]:
        lines.append(f"• <b>{_esc(item['product_name'])}</b>")
        pieces = _piece_count(item["quantity"], item.get("pack_size", 1))
        lines.append(
            f"   {_esc(_quantity(item['quantity']))} {_esc(item['unit_name'])} "
            f"({_esc(pieces)} dona) × {_esc(_money(item['unit_price']))}"
        )
        lines.append(f"   = <b>{_esc(_money(item['line_total']))}</b>")
        if Decimal(str(item["discount_amount"])) > 0:
            lines.append(f"   <i>Chegirma: −{_esc(_money(item['discount_amount']))}</i>")

    lines.extend(
        [
            "",
            SEPARATOR,
            "💰 <b>Hisob-kitob</b>",
            f"Oraliq summa: {_esc(_money(receipt['subtotal']))}",
        ]
    )
    if Decimal(str(receipt["line_discount_amount"])) > 0:
        lines.append(f"Qator chegirmasi: −{_esc(_money(receipt['line_discount_amount']))}")
    if Decimal(str(receipt["sale_discount_amount"])) > 0:
        lines.append(f"Sotuv chegirmasi: −{_esc(_money(receipt['sale_discount_amount']))}")
    lines.extend(
        [
            f"<b>JAMI: {_esc(_money(receipt['total_amount']))}</b>",
            f"✅ To'langan: {_esc(_money(receipt['paid_amount']))}",
        ]
    )
    if Decimal(str(receipt["refunded_amount"])) > 0:
        lines.append(f"↩️ Qaytarilgan: {_esc(_money(receipt['refunded_amount']))}")
    if Decimal(str(receipt["outstanding"])) > 0:
        lines.append(f"💸 Qarz: {_esc(_money(receipt['outstanding']))}")

    payments = [payment for payment in receipt["payments"] if not payment["is_reversal"]]
    if payments:
        lines.append("")
        lines.append("💳 <b>To'lovlar</b>")
        for payment in payments:
            method_key = payment["method"]
            emoji = PAYMENT_EMOJI.get(method_key, "•")
            method = PAYMENT_METHODS.get(method_key, method_key)
            lines.append(f"{emoji} {_esc(method)}: {_esc(_money(payment['amount']))}")

    note = str(receipt.get("note") or "").strip()
    if note:
        if len(note) > MAX_NOTE_LENGTH:
            note = f"{note[: MAX_NOTE_LENGTH - 1]}…"
        lines.append("")
        lines.append(f"📝 Izoh: {_esc(note)}")

    lines.extend(["", SEPARATOR, THANKS])
    return _fit_lines(lines)
