"""Customer-facing Telegram bot: Start, contact linking and receipt delivery.

Long polling is used so local development works without a public HTTPS webhook.
All Telegram calls go through ``notifications.telegram_api`` which keeps the token
out of errors and logs.
"""

import logging
import mimetypes
from html import escape
from pathlib import Path
from typing import Any
from uuid import UUID

from django.conf import settings
from django.core.exceptions import ValidationError as DjangoValidationError

from core.errors import DomainError
from customers.models import Customer
from customers.services import link_telegram_customer
from notifications import telegram_api
from notifications.models import CustomerBotEvent
from notifications.receipts import format_receipt_text
from notifications.telegram_api import TelegramApiError
from shops.models import Shop

logger = logging.getLogger(__name__)

CONTACT_REQUEST_TEXT = "Telefon raqamni ulashish"
HIDE_BUTTON_TEXT = "✖️ Yopish"
REMOVE_KEYBOARD: dict[str, Any] = {"remove_keyboard": True}

WELCOME_TEXT = (
    "Assalomu alaykum, {name}!\n"
    "{shop} do'konining rasmiy botiga xush kelibsiz.\n\n"
    "Xarid kvitansiyalaringiz shu bot orqali yuboriladi.\n"
    "Telefon raqamingizni ulashsangiz, do'kon sizni mijoz sifatida tanidi."
)
EXISTING_TEXT = (
    "Assalomu alaykum, {name}!\n"
    "Siz {shop} do'koni mijoziga ulangansiz. "
    "Xarid kvitansiyalaringiz shu chatga yuboriladi."
)
CONTACT_OK_TEXT = (
    "Rahmat, {name}!\n"
    "Telefon raqamingiz saqlandi: {phone}\n"
    "Endi xarid kvitansiyalaringiz shu chatga keladi."
)
CONTACT_OWN_ONLY = "Iltimos, faqat o'z telefon raqamingizni ulashing."
CONTACT_MISSING = "Telefon raqami topilmadi. Qaytadan urinib ko'ring."
NO_SHOP_TEXT = (
    "Do'kon topilmadi yoki havola eskirgan. "
    "Iltimos, do'kon bergan havola orqali botni qayta oching."
)
NO_SHOP_SELECT_TEXT = (
    "Bu bot bir nechta do'kon uchun ishlaydi. "
    "Do'kon sizga bergan maxsus havola orqali botni qayta oching."
)
HELP_TEXT = (
    "Xarid kvitansiyalaringizni olish uchun /start buyrug'ini yuboring "
    "va telefon raqamingizni ulashing."
)
SUPPORT_HELP_LINE = "Bog'lanish tugmasini yashirish uchun /hide, qayta ochish uchun /menu yuboring."
SUPPORT_CONTACT_TEXT = "Savollar yoki takliflar bo'lsa, biz bilan bog'laning:\n{url}"
HIDE_DONE_TEXT = "Tugmalar yashirildi. Qayta ochish uchun /menu buyrug'ini yuboring."
MENU_OPEN_TEXT = "Tugmalar ochildi."
SUPPORT_BUTTON_DEFAULT_TEXT = "💬 Bog'lanish"
MAX_RECEIPT_PHOTOS = 10
MAX_RECEIPT_PHOTO_BYTES = 10 * 1024 * 1024


def _support_url() -> str:
    url = (settings.SUPPORT_TELEGRAM_URL or "").strip()
    if not url or len(url) > 2048:
        return ""
    if not url.lower().startswith(("https://", "http://", "tg://")):
        return ""
    return url


def _support_button_label() -> str:
    label = (settings.SUPPORT_TELEGRAM_BUTTON_TEXT or "").strip()
    return (label or SUPPORT_BUTTON_DEFAULT_TEXT)[:64]


def _support_reply_keyboard() -> dict[str, Any] | None:
    """Persistent bottom keyboard with the contact and hide buttons."""
    if not _support_url():
        return None
    return {
        "keyboard": [
            [{"text": _support_button_label()}],
            [{"text": HIDE_BUTTON_TEXT}],
        ],
        "resize_keyboard": True,
        "is_persistent": True,
    }


def _contact_keyboard() -> dict[str, Any]:
    """Contact request keyboard; carries the support buttons when configured."""
    rows: list[list[dict[str, Any]]] = [[{"text": CONTACT_REQUEST_TEXT, "request_contact": True}]]
    if _support_url():
        rows.append([{"text": _support_button_label()}])
        rows.append([{"text": HIDE_BUTTON_TEXT}])
    return {
        "keyboard": rows,
        "resize_keyboard": True,
        "one_time_keyboard": True,
    }


def _sender_info(user: dict[str, Any]) -> tuple[str, str]:
    first = str(user.get("first_name") or "").strip()
    last = str(user.get("last_name") or "").strip()
    username = str(user.get("username") or "").strip().lstrip("@")
    full_name = " ".join(part for part in (first, last) if part).strip()
    return full_name or username or "Telegram mijoz", username


def _resolve_shop(payload: str) -> Shop | None:
    cleaned = (payload or "").strip()
    if cleaned:
        if len(cleaned) > 64:
            return None
        try:
            shop_id = UUID(cleaned)
        except (ValueError, AttributeError, TypeError):
            return None
        return Shop.objects.filter(pk=shop_id, is_active=True).first()
    active = list(Shop.objects.filter(is_active=True).order_by("created_at")[:2])
    if len(active) == 1:
        return active[0]
    return None


def _shop_for_telegram_user(user_id: int) -> Shop | None:
    last_start = (
        CustomerBotEvent.objects.filter(
            telegram_id=user_id,
            kind=CustomerBotEvent.Kind.START,
            shop__is_active=True,
        )
        .select_related("shop")
        .order_by("-created_at", "-id")
        .first()
    )
    if last_start is not None:
        return last_start.shop
    customer = (
        Customer.objects.filter(telegram_id=user_id, shop__is_active=True)
        .select_related("shop")
        .order_by("-telegram_linked_at", "-created_at")
        .first()
    )
    if customer is not None:
        return customer.shop
    return _resolve_shop("")


def _keyboard_for_user(user_id: int) -> dict[str, Any]:
    """Show the contact request if the customer has no phone; otherwise support."""
    shop = _shop_for_telegram_user(user_id)
    if shop is not None:
        customer = Customer.objects.filter(shop=shop, telegram_id=user_id).first()
        if customer is not None and not customer.phone:
            return _contact_keyboard()
    return _support_reply_keyboard() or REMOVE_KEYBOARD


def _safe_send(
    chat_id: int,
    text: str,
    reply_markup: dict[str, Any] | None = None,
) -> bool:
    try:
        telegram_api.send_message(chat_id, text, reply_markup=reply_markup)
    except TelegramApiError as exc:
        logger.warning("customer_bot_send_failed error=%s", exc.message)
        return False
    return True


def _create_event(
    *,
    shop: Shop,
    customer: Customer | None,
    kind: str,
    status: str,
    user_id: int,
    username: str,
    display_name: str,
    message: str,
    sale: Any = None,
    sale_number: str = "",
    error: str = "",
) -> CustomerBotEvent:
    return CustomerBotEvent.objects.create(
        shop=shop,
        customer=customer,
        sale=sale,
        kind=kind,
        status=status,
        telegram_id=user_id,
        telegram_username=username,
        telegram_name=display_name,
        sale_number=sale_number,
        message=message,
        error=error,
    )


def _mark_delivery_failed(event: CustomerBotEvent) -> None:
    event.status = CustomerBotEvent.Status.FAILED
    event.error = "Telegram xabari yuborilmadi"
    event.save(update_fields=["status", "error", "updated_at"])


def _handle_start(
    chat_id: int,
    user_id: int,
    user: dict[str, Any],
    payload: str,
) -> str:
    shop = _resolve_shop(payload)
    cleaned_payload = payload.strip()
    if shop is None and not cleaned_payload:
        # Plain https://t.me/<bot> opens /start without a shop payload. Reuse
        # the shop this Telegram user already reached through an invite link.
        shop = _shop_for_telegram_user(user_id)
    display_name, username = _sender_info(user)
    if shop is None:
        _safe_send(chat_id, NO_SHOP_TEXT if cleaned_payload else NO_SHOP_SELECT_TEXT)
        return "no_shop"

    try:
        customer, _created = link_telegram_customer(
            shop,
            telegram_id=user_id,
            telegram_username=username,
            name=display_name,
        )
    except DomainError as exc:
        _safe_send(chat_id, exc.message)
        logger.warning("customer_bot_start_rejected error=%s", exc.code)
        return "error"

    support_keyboard = _support_reply_keyboard()
    if customer.phone:
        text = EXISTING_TEXT.format(name=customer.name, shop=shop.name)
        keyboard = support_keyboard or REMOVE_KEYBOARD
    else:
        text = WELCOME_TEXT.format(name=customer.name, shop=shop.name)
        keyboard = _contact_keyboard()

    event = _create_event(
        shop=shop,
        customer=customer,
        kind=CustomerBotEvent.Kind.START,
        status=CustomerBotEvent.Status.LINKED,
        user_id=user_id,
        username=username,
        display_name=display_name,
        message=text,
    )
    if not _safe_send(chat_id, text, reply_markup=keyboard):
        _mark_delivery_failed(event)
    return "start"


def _handle_contact(
    chat_id: int,
    user_id: int,
    user: dict[str, Any],
    contact: dict[str, Any],
) -> str:
    contact_user_id = contact.get("user_id")
    if contact_user_id is not None:
        try:
            same_user = int(contact_user_id) == user_id
        except (TypeError, ValueError):
            same_user = False
        if not same_user:
            _safe_send(chat_id, CONTACT_OWN_ONLY)
            return "rejected"

    phone = contact.get("phone_number")
    if not isinstance(phone, str) or not phone.strip():
        _safe_send(chat_id, CONTACT_MISSING)
        return "invalid_contact"

    shop = _shop_for_telegram_user(user_id)
    display_name, username = _sender_info(user)
    if not display_name or display_name == "Telegram mijoz":
        contact_name = " ".join(
            part
            for part in (
                str(contact.get("first_name") or "").strip(),
                str(contact.get("last_name") or "").strip(),
            )
            if part
        )
        if contact_name:
            display_name = contact_name
    if shop is None:
        _safe_send(chat_id, NO_SHOP_TEXT)
        return "no_shop"

    try:
        customer, _created = link_telegram_customer(
            shop,
            telegram_id=user_id,
            telegram_username=username,
            name=display_name,
            phone=phone,
        )
    except DomainError as exc:
        _safe_send(chat_id, exc.message)
        _create_event(
            shop=shop,
            customer=None,
            kind=CustomerBotEvent.Kind.CONTACT,
            status=CustomerBotEvent.Status.FAILED,
            user_id=user_id,
            username=username,
            display_name=display_name,
            message=exc.message,
            error=exc.code,
        )
        logger.warning("customer_bot_contact_rejected error=%s", exc.code)
        return "error"

    # A placeholder created on Start may have been merged into an existing
    # customer with this phone; point earlier Start events at the linked profile.
    CustomerBotEvent.objects.filter(
        shop=shop,
        telegram_id=user_id,
        kind=CustomerBotEvent.Kind.START,
    ).update(customer=customer)

    text = CONTACT_OK_TEXT.format(name=customer.name, phone=customer.phone)
    event = _create_event(
        shop=shop,
        customer=customer,
        kind=CustomerBotEvent.Kind.CONTACT,
        status=CustomerBotEvent.Status.LINKED,
        user_id=user_id,
        username=username,
        display_name=display_name,
        message=text,
    )
    if not _safe_send(
        chat_id,
        text,
        reply_markup=_support_reply_keyboard() or REMOVE_KEYBOARD,
    ):
        _mark_delivery_failed(event)
    return "contact"


def process_update(update: dict[str, Any]) -> str:
    """Process one Telegram Update. Returns a short action name for tests/logs."""
    message = update.get("message")
    if not isinstance(message, dict):
        return "ignored"
    chat = message.get("chat")
    user = message.get("from")
    if not isinstance(chat, dict) or not isinstance(user, dict):
        return "ignored"
    if chat.get("type") != "private":
        return "ignored"
    chat_id = chat.get("id")
    user_id = user.get("id")
    if not isinstance(chat_id, int) or not isinstance(user_id, int) or user_id <= 0:
        return "ignored"

    raw_text = message.get("text")
    text = raw_text.strip() if isinstance(raw_text, str) else ""
    parts = text.split(maxsplit=1)
    head = parts[0].lower().split("@", 1)[0] if parts else ""
    if head == "/start":
        payload = parts[1].strip() if len(parts) > 1 else ""
        return _handle_start(chat_id, user_id, user, payload)
    if isinstance(message.get("contact"), dict):
        return _handle_contact(chat_id, user_id, user, message["contact"])
    if head in {"/help", "help", "/yordam", "yordam"}:
        help_text = HELP_TEXT
        if _support_url():
            help_text = f"{HELP_TEXT}\n\n{SUPPORT_HELP_LINE}"
        _safe_send(chat_id, help_text, reply_markup=_support_reply_keyboard())
        return "help"
    if _support_url():
        folded = text.casefold()
        if head in {"/hide", "hide", "/yopish", "yopish"} or folded == HIDE_BUTTON_TEXT.casefold():
            _safe_send(chat_id, HIDE_DONE_TEXT, reply_markup=REMOVE_KEYBOARD)
            return "hide"
        if head in {"/menu", "menu", "/show", "show", "/ochish", "ochish"}:
            _safe_send(
                chat_id,
                MENU_OPEN_TEXT,
                reply_markup=_keyboard_for_user(user_id),
            )
            return "menu"
        if (
            head
            in {
                "/contact",
                "contact",
                "/aloqa",
                "aloqa",
                "bog'lanish",
                "boglanish",
            }
            or folded == _support_button_label().casefold()
        ):
            _safe_send(
                chat_id,
                SUPPORT_CONTACT_TEXT.format(url=_support_url()),
                reply_markup=_keyboard_for_user(user_id),
            )
            return "support"
    _safe_send(chat_id, HELP_TEXT, reply_markup=_support_reply_keyboard())
    return "help"


def _receipt_photo_payloads(sale: Any) -> list[dict[str, Any]]:
    """Read up to ten distinct product images for a receipt album."""
    photos: list[dict[str, Any]] = []
    seen_products: set[Any] = set()
    for item in sale.items.all():
        if len(photos) >= MAX_RECEIPT_PHOTOS:
            break
        product = item.product
        if product.id in seen_products:
            continue
        seen_products.add(product.id)
        image = product.image
        if not image:
            continue
        try:
            path = Path(image.path)
            if not path.is_file():
                continue
            size = path.stat().st_size
            if size <= 0 or size > MAX_RECEIPT_PHOTO_BYTES:
                logger.warning(
                    "customer_bot_receipt_photo_skipped sale_id=%s product_id=%s size=%s",
                    sale.id,
                    product.id,
                    size,
                )
                continue
            content = path.read_bytes()
        except (OSError, ValueError):
            logger.warning(
                "customer_bot_receipt_photo_missing sale_id=%s product_id=%s",
                sale.id,
                product.id,
            )
            continue
        content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        photos.append(
            {
                "filename": f"photo{len(photos) + 1}{path.suffix.lower() or '.jpg'}",
                "content": content,
                "content_type": content_type,
                "caption": f"<b>{escape(item.product_name, quote=False)}</b>",
            }
        )
    return photos


def _send_receipt_photos(chat_id: int, sale: Any) -> bool:
    """Best-effort product images, sent after the receipt text."""
    photos = _receipt_photo_payloads(sale)
    if not photos:
        return True
    try:
        if len(photos) == 1:
            photo = photos[0]
            telegram_api.send_photo(
                chat_id,
                photo=(photo["filename"], photo["content"], photo["content_type"]),
                caption=photo["caption"],
                parse_mode="HTML",
            )
        else:
            media: list[dict[str, Any]] = []
            files: dict[str, tuple[str, bytes, str]] = {}
            for index, photo in enumerate(photos):
                key = f"photo{index}"
                files[key] = (photo["filename"], photo["content"], photo["content_type"])
                media.append(
                    {
                        "type": "photo",
                        "media": f"attach://{key}",
                        "caption": photo["caption"],
                        "parse_mode": "HTML",
                    }
                )
            telegram_api.send_media_group(chat_id, media=media, files=files)
    except TelegramApiError as exc:
        logger.warning(
            "customer_bot_receipt_photos_failed sale_id=%s error=%s",
            sale.id,
            exc.message,
        )
        return False
    return True


def send_sale_receipt_for_sale(sale_id: str) -> str:
    """Send the sale receipt to the linked customer. Safe to call from Celery."""
    from sales.models import Sale

    try:
        sale = (
            Sale.objects.select_related("shop", "customer", "created_by")
            .prefetch_related("items__product", "payments")
            .filter(pk=sale_id)
            .first()
        )
    except (ValueError, DjangoValidationError):
        return "invalid_sale"
    if sale is None:
        return "sale_not_found"
    customer = sale.customer
    if customer is None or customer.telegram_id is None:
        return "not_linked"

    text = format_receipt_text(sale)
    event = (
        CustomerBotEvent.objects.filter(
            sale=sale,
            kind=CustomerBotEvent.Kind.RECEIPT,
            status=CustomerBotEvent.Status.SENT,
        )
        .order_by("-created_at")
        .first()
    )
    if event is not None:
        return "already_sent"
    event = (
        CustomerBotEvent.objects.filter(
            sale=sale,
            kind=CustomerBotEvent.Kind.RECEIPT,
        )
        .order_by("-created_at")
        .first()
    )
    if event is None:
        event = _create_event(
            shop=sale.shop,
            customer=customer,
            kind=CustomerBotEvent.Kind.RECEIPT,
            status=CustomerBotEvent.Status.RECEIVED,
            user_id=customer.telegram_id,
            username=customer.telegram_username,
            display_name=customer.name,
            message=text,
            sale=sale,
            sale_number=sale.number,
        )
    else:
        event.customer = customer
        event.telegram_id = customer.telegram_id
        event.telegram_username = customer.telegram_username
        event.telegram_name = customer.name
        event.message = text
        event.sale_number = sale.number
        event.error = ""
        event.status = CustomerBotEvent.Status.RECEIVED
        event.save(
            update_fields=[
                "customer",
                "telegram_id",
                "telegram_username",
                "telegram_name",
                "message",
                "sale_number",
                "error",
                "status",
                "updated_at",
            ]
        )

    try:
        telegram_api.send_message(customer.telegram_id, text, parse_mode="HTML")
    except TelegramApiError as exc:
        event.status = CustomerBotEvent.Status.FAILED
        event.error = exc.message
        event.save(update_fields=["status", "error", "updated_at"])
        logger.warning(
            "customer_bot_receipt_failed sale_id=%s event_id=%s error=%s",
            sale.id,
            event.id,
            exc.message,
        )
        return "failed"
    event.status = CustomerBotEvent.Status.SENT
    event.error = ""
    event.save(update_fields=["status", "error", "updated_at"])
    _send_receipt_photos(customer.telegram_id, sale)
    return "sent"
