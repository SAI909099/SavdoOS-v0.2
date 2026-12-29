"""Customer bot: Start events, contact linking and sale receipt delivery."""

from decimal import Decimal
from typing import Any
from uuid import uuid4

import pytest
from django.core.files.base import ContentFile
from rest_framework.test import APIClient

from core.models import AuditLog
from customers.models import Customer
from customers.services import create_customer, link_telegram_customer
from notifications import telegram_api
from notifications.customer_bot import process_update, send_sale_receipt_for_sale
from notifications.models import CustomerBotEvent
from notifications.telegram_api import TelegramApiError
from sales.services import create_sale
from tests.helpers_sales import line, make_product, make_tenant

pytestmark = pytest.mark.django_db


def _start_update(
    *,
    user_id: int = 777_000_001,
    username: str = "aziz",
    first_name: str = "Aziz",
    last_name: str = "Karimov",
    payload: str = "",
) -> dict[str, Any]:
    text = f"/start {payload}".strip()
    return {
        "update_id": 1,
        "message": {
            "message_id": 1,
            "from": {
                "id": user_id,
                "is_bot": False,
                "first_name": first_name,
                "last_name": last_name,
                "username": username,
            },
            "chat": {"id": user_id, "type": "private"},
            "date": 0,
            "text": text,
        },
    }


def _contact_update(
    *,
    user_id: int = 777_000_001,
    phone: str = "+998901234567",
    contact_user_id: int | None = None,
    username: str = "aziz",
    first_name: str = "Aziz",
    last_name: str = "Karimov",
) -> dict[str, Any]:
    return {
        "update_id": 2,
        "message": {
            "message_id": 2,
            "from": {
                "id": user_id,
                "is_bot": False,
                "first_name": first_name,
                "last_name": last_name,
                "username": username,
            },
            "chat": {"id": user_id, "type": "private"},
            "date": 0,
            "contact": {
                "phone_number": phone,
                "first_name": first_name,
                "last_name": last_name,
                "user_id": user_id if contact_user_id is None else contact_user_id,
            },
        },
    }


def _text_update(
    text: str,
    *,
    user_id: int = 777_000_001,
    username: str = "aziz",
) -> dict[str, Any]:
    return {
        "update_id": 3,
        "message": {
            "message_id": 3,
            "from": {
                "id": user_id,
                "is_bot": False,
                "first_name": "Aziz",
                "username": username,
            },
            "chat": {"id": user_id, "type": "private"},
            "date": 0,
            "text": text,
        },
    }


def _fake_sender(sent: list[dict[str, Any]]):
    def fake_send(
        chat_id: int | str,
        text: str,
        *,
        reply_markup: dict[str, Any] | None = None,
        parse_mode: str | None = None,
    ) -> dict[str, Any]:
        sent.append(
            {
                "chat_id": chat_id,
                "text": text,
                "reply_markup": reply_markup,
                "parse_mode": parse_mode,
            }
        )
        return {"message_id": 1}

    return fake_send


def _fake_photo_sender(sent: list[dict[str, Any]]):
    def fake_send_photo(
        chat_id: int | str,
        *,
        photo: tuple[str, bytes, str],
        caption: str | None = None,
        parse_mode: str | None = None,
    ) -> dict[str, Any]:
        sent.append(
            {
                "chat_id": chat_id,
                "photo": photo,
                "caption": caption,
                "parse_mode": parse_mode,
            }
        )
        return {"message_id": 2}

    return fake_send_photo


def _fake_album_sender(sent: list[dict[str, Any]]):
    def fake_send_media_group(
        chat_id: int | str,
        *,
        media: list[dict[str, Any]],
        files: dict[str, tuple[str, bytes, str]],
    ) -> list[Any]:
        sent.append({"chat_id": chat_id, "media": media, "files": files})
        return []

    return fake_send_media_group


def _attach_image(product: Any, name: str, content: bytes) -> None:
    product.image.save(name, ContentFile(content), save=True)


def _make_sale(
    shop: Any,
    owner: Any,
    customer: Any | None = None,
    *,
    pack_size: int = 6,
    quantity: str = "2",
    retail: str = "10000.00",
) -> Any:
    product = make_product(
        shop,
        owner,
        "Shakar",
        retail=retail,
        stock="20.000",
        pack_size=pack_size,
    )
    total = Decimal(quantity) * Decimal(retail)
    sale, _ = create_sale(
        shop,
        owner,
        operation_id=uuid4(),
        customer_id=customer.pk if customer else None,
        items=[line(product, quantity)],
        payments=[{"method": "cash", "amount": total}],
    )
    return sale


def test_start_creates_customer_and_event_visible_to_shop(monkeypatch: Any) -> None:
    _owner, shop = make_tenant("Baraka")
    sent: list[dict[str, Any]] = []
    monkeypatch.setattr(telegram_api, "send_message", _fake_sender(sent))

    action = process_update(_start_update(user_id=777_000_001, username="aziz"))

    assert action == "start"
    customer = Customer.objects.get(shop=shop, telegram_id=777_000_001)
    assert customer.name == "Aziz Karimov"
    assert customer.phone == ""
    assert customer.telegram_username == "aziz"
    assert customer.telegram_linked_at is not None
    assert customer.is_archived is False

    event = CustomerBotEvent.objects.get(shop=shop, kind=CustomerBotEvent.Kind.START)
    assert event.customer_id == customer.id
    assert event.status == CustomerBotEvent.Status.LINKED
    assert event.telegram_name == "Aziz Karimov"
    assert event.telegram_username == "aziz"
    assert event.message.startswith("Assalomu alaykum, Aziz Karimov!")
    assert AuditLog.objects.filter(
        shop=shop,
        action="customer.telegram_linked",
        entity_id=customer.id,
    ).exists()

    assert len(sent) == 1
    assert sent[0]["chat_id"] == 777_000_001
    assert "Baraka" in sent[0]["text"]
    assert sent[0]["reply_markup"]["keyboard"][0][0]["request_contact"] is True


def test_start_payload_selects_shop_and_ambiguous_start_is_rejected(monkeypatch: Any) -> None:
    _owner_a, shop_a = make_tenant("A do'kon")
    _owner_b, shop_b = make_tenant("B do'kon")
    sent: list[dict[str, Any]] = []
    monkeypatch.setattr(telegram_api, "send_message", _fake_sender(sent))

    ambiguous = process_update(_start_update(user_id=777_000_002))
    assert ambiguous == "no_shop"
    assert not Customer.objects.filter(telegram_id=777_000_002).exists()
    assert "bir nechta do'kon" in sent[-1]["text"]

    selected = process_update(_start_update(user_id=777_000_002, payload=str(shop_b.id)))
    assert selected == "start"
    customer = Customer.objects.get(telegram_id=777_000_002)
    assert customer.shop_id == shop_b.id
    assert not Customer.objects.filter(shop=shop_a, telegram_id=777_000_002).exists()


def test_plain_start_reuses_the_shop_from_the_users_last_invite(
    monkeypatch: Any,
) -> None:
    _owner_a, shop_a = make_tenant("A do'kon")
    _owner_b, shop_b = make_tenant("B do'kon")
    sent: list[dict[str, Any]] = []
    monkeypatch.setattr(telegram_api, "send_message", _fake_sender(sent))

    assert process_update(_start_update(user_id=777_000_012, payload=str(shop_b.id))) == "start"
    sent.clear()

    # Opening https://t.me/<bot> directly sends /start with no payload. It must
    # continue the shop this Telegram account already linked to.
    assert process_update(_start_update(user_id=777_000_012)) == "start"
    assert len(sent) == 1
    assert "B do'kon" in sent[0]["text"]
    assert Customer.objects.filter(telegram_id=777_000_012, shop=shop_b).exists()
    assert not Customer.objects.filter(telegram_id=777_000_012, shop=shop_a).exists()
    assert (
        CustomerBotEvent.objects.filter(
            telegram_id=777_000_012,
            shop=shop_b,
            kind=CustomerBotEvent.Kind.START,
        ).count()
        == 2
    )

    # A non-empty but invalid invite is still rejected; it must not silently
    # fall back to the previous shop.
    sent.clear()
    assert process_update(_start_update(user_id=777_000_012, payload="not-a-shop-id")) == "no_shop"
    assert "havola eskirgan" in sent[-1]["text"]


def test_contact_merges_existing_phone_customer_and_events(monkeypatch: Any) -> None:
    owner, shop = make_tenant("Baraka")
    existing = create_customer(shop, owner, name="Aziz Karimov", phone="901234567")
    sent: list[dict[str, Any]] = []
    monkeypatch.setattr(telegram_api, "send_message", _fake_sender(sent))

    process_update(_start_update(user_id=777_000_003, username="aziz"))
    placeholder = Customer.objects.get(shop=shop, telegram_id=777_000_003)
    assert placeholder.id != existing.id
    assert placeholder.phone == ""

    action = process_update(
        _contact_update(user_id=777_000_003, phone="90 123 45 67", username="aziz")
    )

    assert action == "contact"
    linked = Customer.objects.get(shop=shop, phone="+998901234567")
    assert linked.id == existing.id
    assert linked.telegram_id == 777_000_003
    assert linked.telegram_username == "aziz"
    assert linked.telegram_linked_at is not None
    assert linked.name == "Aziz Karimov"

    placeholder.refresh_from_db()
    assert placeholder.is_archived is True
    assert placeholder.telegram_id is None
    assert "birlashtirildi" in placeholder.note
    assert Customer.objects.filter(shop=shop, phone="+998901234567").count() == 1

    start_event = CustomerBotEvent.objects.get(
        shop=shop,
        kind=CustomerBotEvent.Kind.START,
    )
    assert start_event.customer_id == linked.id
    contact_event = CustomerBotEvent.objects.get(
        shop=shop,
        kind=CustomerBotEvent.Kind.CONTACT,
    )
    assert contact_event.customer_id == linked.id
    assert contact_event.status == CustomerBotEvent.Status.LINKED
    assert "Telefon raqamingiz saqlandi" in sent[-1]["text"]
    assert AuditLog.objects.filter(
        shop=shop,
        action="customer.telegram_merged",
        entity_id=linked.id,
    ).exists()


def test_contact_rejects_someone_elses_contact(monkeypatch: Any) -> None:
    _owner, _shop = make_tenant("Baraka")
    sent: list[dict[str, Any]] = []
    monkeypatch.setattr(telegram_api, "send_message", _fake_sender(sent))

    action = process_update(_contact_update(contact_user_id=999_999))

    assert action == "rejected"
    assert "faqat o'z telefon" in sent[-1]["text"]
    assert not Customer.objects.exists()


def test_start_event_is_logged_even_when_bot_reply_fails(monkeypatch: Any) -> None:
    _owner, shop = make_tenant("Baraka")

    def failing_send(*args: Any, **kwargs: Any) -> Any:
        raise TelegramApiError("Forbidden: bot was blocked by the user", code=403)

    monkeypatch.setattr(telegram_api, "send_message", failing_send)

    action = process_update(_start_update(user_id=777_000_004))

    assert action == "start"
    event = CustomerBotEvent.objects.get(shop=shop, kind=CustomerBotEvent.Kind.START)
    assert event.status == CustomerBotEvent.Status.FAILED
    assert event.error == "Telegram xabari yuborilmadi"
    assert Customer.objects.filter(shop=shop, telegram_id=777_000_004).exists()


def test_sale_receipt_is_sent_and_logged_once(monkeypatch: Any) -> None:
    owner, shop = make_tenant("Baraka")
    customer, _ = link_telegram_customer(
        shop,
        telegram_id=777_000_005,
        telegram_username="aziz",
        name="Aziz Karimov",
        phone="901234567",
    )
    sale = _make_sale(shop, owner, customer)
    sent: list[dict[str, Any]] = []
    monkeypatch.setattr(telegram_api, "send_message", _fake_sender(sent))

    result = send_sale_receipt_for_sale(str(sale.id))

    assert result == "sent"
    assert len(sent) == 1
    assert sent[0]["chat_id"] == 777_000_005
    assert sent[0]["parse_mode"] == "HTML"
    text = sent[0]["text"]
    assert "🏪 <b>Baraka</b>" in text
    assert f"<code>{sale.number}</code>" in text
    assert "• <b>Shakar</b>" in text
    assert "2 pachka (12 dona) × 10 000 so'm" in text
    assert "= <b>20 000 so'm</b>" in text
    assert "<b>JAMI: 20 000 so'm</b>" in text
    assert "✅ To'langan: 20 000 so'm" in text
    assert "💵 Naqd: 20 000 so'm" in text
    assert "🙏 <b>Xaridingiz uchun rahmat!</b>" in text
    assert "Kassir" not in text
    assert "Ali Valiyev" not in text
    assert "Ichki kvitansiya" not in text
    assert "fiskal" not in text.lower()

    event = CustomerBotEvent.objects.get(sale=sale, kind=CustomerBotEvent.Kind.RECEIPT)
    assert event.status == CustomerBotEvent.Status.SENT
    assert event.customer_id == customer.id
    assert event.sale_number == sale.number
    assert event.telegram_id == 777_000_005
    assert event.message == text

    again = send_sale_receipt_for_sale(str(sale.id))
    assert again == "already_sent"
    assert len(sent) == 1


def test_telegram_receipt_shows_total_pieces_for_one_pack(monkeypatch: Any) -> None:
    owner, shop = make_tenant("Baraka")
    customer, _ = link_telegram_customer(
        shop,
        telegram_id=777_000_099,
        name="Aziz Karimov",
        phone="901234567",
    )
    sale = _make_sale(
        shop,
        owner,
        customer,
        pack_size=6,
        quantity="1",
        retail="350000.00",
    )
    sent: list[dict[str, Any]] = []
    monkeypatch.setattr(telegram_api, "send_message", _fake_sender(sent))

    assert send_sale_receipt_for_sale(str(sale.id)) == "sent"

    text = sent[0]["text"]
    assert "1 pachka (6 dona) × 350 000 so'm" in text
    assert "= <b>350 000 so'm</b>" in text


def test_sale_receipt_includes_product_image(
    settings: Any,
    tmp_path: Any,
    monkeypatch: Any,
) -> None:
    settings.MEDIA_ROOT = str(tmp_path)
    owner, shop = make_tenant("Baraka")
    customer, _ = link_telegram_customer(
        shop,
        telegram_id=777_000_013,
        name="Aziz Karimov",
    )
    product = make_product(shop, owner, "Shakar", retail="10000.00", stock="20.000")
    _attach_image(product, "shakar.png", b"product-image-bytes")
    sale, _ = create_sale(
        shop,
        owner,
        operation_id=uuid4(),
        customer_id=customer.pk,
        items=[line(product, "2")],
        payments=[{"method": "cash", "amount": Decimal("20000.00")}],
    )
    sent: list[dict[str, Any]] = []
    photos: list[dict[str, Any]] = []
    albums: list[dict[str, Any]] = []
    monkeypatch.setattr(telegram_api, "send_message", _fake_sender(sent))
    monkeypatch.setattr(telegram_api, "send_photo", _fake_photo_sender(photos))
    monkeypatch.setattr(telegram_api, "send_media_group", _fake_album_sender(albums))

    assert send_sale_receipt_for_sale(str(sale.id)) == "sent"

    assert len(sent) == 1
    assert len(photos) == 1
    assert albums == []
    photo = photos[0]
    assert photo["chat_id"] == 777_000_013
    filename, content, content_type = photo["photo"]
    assert filename == "photo1.png"
    assert content == b"product-image-bytes"
    assert content_type == "image/png"
    assert photo["caption"] == "<b>Shakar</b>"
    assert photo["parse_mode"] == "HTML"


def test_sale_receipt_groups_multiple_product_images_into_an_album(
    settings: Any,
    tmp_path: Any,
    monkeypatch: Any,
) -> None:
    settings.MEDIA_ROOT = str(tmp_path)
    owner, shop = make_tenant("Baraka")
    customer, _ = link_telegram_customer(
        shop,
        telegram_id=777_000_014,
        name="Aziz Karimov",
    )
    products = [
        make_product(shop, owner, "Shakar", retail="10000.00", stock="20.000"),
        make_product(shop, owner, "Tuz", retail="5000.00", stock="20.000"),
    ]
    for product, filename in zip(products, ("shakar.jpg", "tuz.png"), strict=True):
        _attach_image(product, filename, f"{product.name}-bytes".encode())
    sale, _ = create_sale(
        shop,
        owner,
        operation_id=uuid4(),
        customer_id=customer.pk,
        items=[line(product, "1") for product in products],
        payments=[{"method": "cash", "amount": Decimal("15000.00")}],
    )
    sent: list[dict[str, Any]] = []
    photos: list[dict[str, Any]] = []
    albums: list[dict[str, Any]] = []
    monkeypatch.setattr(telegram_api, "send_message", _fake_sender(sent))
    monkeypatch.setattr(telegram_api, "send_photo", _fake_photo_sender(photos))
    monkeypatch.setattr(telegram_api, "send_media_group", _fake_album_sender(albums))

    assert send_sale_receipt_for_sale(str(sale.id)) == "sent"

    assert len(sent) == 1
    assert photos == []
    assert len(albums) == 1
    album = albums[0]
    assert album["chat_id"] == 777_000_014
    assert [item["media"] for item in album["media"]] == [
        "attach://photo0",
        "attach://photo1",
    ]
    assert [item["caption"] for item in album["media"]] == ["<b>Shakar</b>", "<b>Tuz</b>"]
    assert set(album["files"]) == {"photo0", "photo1"}
    assert album["files"]["photo0"][0] == "photo1.jpg"
    assert album["files"]["photo0"][1] == b"Shakar-bytes"
    assert album["files"]["photo0"][2] == "image/jpeg"
    assert album["files"]["photo1"][0] == "photo2.png"
    assert album["files"]["photo1"][1] == b"Tuz-bytes"
    assert album["files"]["photo1"][2] == "image/png"


def test_receipt_text_is_still_sent_if_photo_upload_fails(
    settings: Any,
    tmp_path: Any,
    monkeypatch: Any,
) -> None:
    settings.MEDIA_ROOT = str(tmp_path)
    owner, shop = make_tenant("Baraka")
    customer, _ = link_telegram_customer(shop, telegram_id=777_000_015, name="Aziz")
    product = make_product(shop, owner, "Shakar", retail="10000.00", stock="20.000")
    _attach_image(product, "shakar.png", b"photo-bytes")
    sale, _ = create_sale(
        shop,
        owner,
        operation_id=uuid4(),
        customer_id=customer.pk,
        items=[line(product, "1")],
        payments=[{"method": "cash", "amount": Decimal("10000.00")}],
    )
    sent: list[dict[str, Any]] = []
    monkeypatch.setattr(telegram_api, "send_message", _fake_sender(sent))

    def failing_photo(*args: Any, **kwargs: Any) -> Any:
        raise TelegramApiError("Bad Request: photo is too big", code=400)

    monkeypatch.setattr(telegram_api, "send_photo", failing_photo)

    assert send_sale_receipt_for_sale(str(sale.id)) == "sent"
    assert len(sent) == 1
    event = CustomerBotEvent.objects.get(sale=sale, kind=CustomerBotEvent.Kind.RECEIPT)
    assert event.status == CustomerBotEvent.Status.SENT
    assert event.error == ""


def test_sale_receipt_escapes_html_and_keeps_clean_preview(monkeypatch: Any) -> None:
    from notifications.serializers import CustomerBotEventSerializer

    owner, shop = make_tenant("Baraka & Co")
    customer, _ = link_telegram_customer(
        shop,
        telegram_id=777_000_009,
        name="Aziz <Karimov>",
    )
    sale = _make_sale(shop, owner, customer)
    sale.note = "Eshik oldiga <qo'ng'iroq> & kuting"
    sale.save(update_fields=["note"])
    sent: list[dict[str, Any]] = []
    monkeypatch.setattr(telegram_api, "send_message", _fake_sender(sent))

    assert send_sale_receipt_for_sale(str(sale.id)) == "sent"

    text = sent[0]["text"]
    assert "Baraka &amp; Co" in text
    assert "Aziz &lt;Karimov&gt;" in text
    assert "Eshik oldiga &lt;qo'ng'iroq&gt; &amp; kuting" in text

    event = CustomerBotEvent.objects.get(sale=sale, kind=CustomerBotEvent.Kind.RECEIPT)
    preview = CustomerBotEventSerializer(event).data["message_preview"]
    assert "<b>" not in preview
    assert "<code>" not in preview
    assert "&lt;" not in preview
    assert "Baraka & Co" in preview


def test_support_bottom_button_replaces_receipt_button(
    settings: Any,
    monkeypatch: Any,
) -> None:
    url = "https://t.me/Abdulazizxon_Sulaymonov"
    settings.SUPPORT_TELEGRAM_URL = url
    settings.SUPPORT_TELEGRAM_BUTTON_TEXT = "💬 Bog'lanish"
    support_kb = {
        "keyboard": [
            [{"text": "💬 Bog'lanish"}],
            [{"text": "✖️ Yopish"}],
        ],
        "resize_keyboard": True,
        "is_persistent": True,
    }
    contact_kb = {
        "keyboard": [
            [
                {
                    "text": "Telefon raqamni ulashish",
                    "request_contact": True,
                }
            ],
            [{"text": "💬 Bog'lanish"}],
            [{"text": "✖️ Yopish"}],
        ],
        "resize_keyboard": True,
        "one_time_keyboard": True,
    }
    owner, shop = make_tenant("Baraka")
    sent: list[dict[str, Any]] = []
    monkeypatch.setattr(telegram_api, "send_message", _fake_sender(sent))

    assert process_update(_text_update("/help")) == "help"
    assert sent[-1]["reply_markup"] == support_kb
    assert "/hide" in sent[-1]["text"]
    assert "/menu" in sent[-1]["text"]

    sent.clear()
    assert process_update(_start_update(user_id=777_000_010)) == "start"
    assert len(sent) == 1
    assert sent[0]["reply_markup"] == contact_kb
    customer = Customer.objects.get(shop=shop, telegram_id=777_000_010)

    sent.clear()
    assert process_update(_text_update("💬 Bog'lanish", user_id=777_000_010)) == "support"
    assert url in sent[-1]["text"]
    assert sent[-1]["reply_markup"] == contact_kb

    sent.clear()
    process_update(_contact_update(user_id=777_000_010, phone="+998901234567"))
    assert sent[-1]["reply_markup"] == support_kb

    sent.clear()
    sale = _make_sale(shop, owner, customer)
    assert send_sale_receipt_for_sale(str(sale.id)) == "sent"
    assert len(sent) == 1
    assert sent[0]["parse_mode"] == "HTML"
    assert sent[0]["reply_markup"] is None

    sent.clear()
    process_update(_start_update(user_id=777_000_010))
    assert sent[-1]["reply_markup"] == support_kb

    sent.clear()
    assert process_update(_text_update("💬 Bog'lanish", user_id=777_000_010)) == "support"
    assert url in sent[-1]["text"]
    assert sent[-1]["reply_markup"] == support_kb

    sent.clear()
    assert process_update(_text_update("✖️ Yopish", user_id=777_000_010)) == "hide"
    assert sent[-1]["reply_markup"] == {"remove_keyboard": True}
    assert "/menu" in sent[-1]["text"]

    sent.clear()
    assert process_update(_text_update("/menu", user_id=777_000_010)) == "menu"
    assert sent[-1]["reply_markup"] == support_kb


def test_support_button_ignores_invalid_url_and_empty_config(
    settings: Any,
    monkeypatch: Any,
) -> None:
    owner, shop = make_tenant("Baraka")
    customer, _ = link_telegram_customer(shop, telegram_id=777_000_011, name="Aziz")
    sale = _make_sale(shop, owner, customer)
    sent: list[dict[str, Any]] = []
    monkeypatch.setattr(telegram_api, "send_message", _fake_sender(sent))

    settings.SUPPORT_TELEGRAM_URL = "javascript:alert(1)"
    process_update(_text_update("/help", user_id=777_000_011))
    assert sent[-1]["reply_markup"] is None
    assert send_sale_receipt_for_sale(str(sale.id)) == "sent"
    assert sent[-1]["reply_markup"] is None

    settings.SUPPORT_TELEGRAM_URL = ""
    sent.clear()
    process_update(_text_update("/help", user_id=777_000_011))
    assert sent[-1]["reply_markup"] is None


def test_sale_receipt_failure_is_logged_without_leaking_token(monkeypatch: Any) -> None:
    owner, shop = make_tenant("Baraka")
    customer, _ = link_telegram_customer(
        shop,
        telegram_id=777_000_006,
        name="Aziz Karimov",
    )
    sale = _make_sale(shop, owner, customer)

    def failing_send(*args: Any, **kwargs: Any) -> Any:
        raise TelegramApiError("Forbidden: bot was blocked by the user", code=403)

    monkeypatch.setattr(telegram_api, "send_message", failing_send)

    result = send_sale_receipt_for_sale(str(sale.id))

    assert result == "failed"
    event = CustomerBotEvent.objects.get(sale=sale, kind=CustomerBotEvent.Kind.RECEIPT)
    assert event.status == CustomerBotEvent.Status.FAILED
    assert event.error == "Forbidden: bot was blocked by the user"


def test_receipt_is_skipped_for_customer_without_telegram() -> None:
    owner, shop = make_tenant("Baraka")
    customer = create_customer(shop, owner, name="Aziz", phone="901234567")
    sale = _make_sale(shop, owner, customer)

    assert send_sale_receipt_for_sale(str(sale.id)) == "not_linked"
    assert not CustomerBotEvent.objects.filter(sale=sale).exists()
    assert send_sale_receipt_for_sale(str(uuid4())) == "sale_not_found"


def test_create_sale_enqueues_receipt_only_after_commit_for_linked_customer(
    monkeypatch: Any,
    django_capture_on_commit_callbacks: Any,
) -> None:
    owner, shop = make_tenant("Baraka")
    linked, _ = link_telegram_customer(shop, telegram_id=777_000_007, name="Aziz")
    plain = create_customer(shop, owner, name="Bekzod", phone="902223344")
    product = make_product(shop, owner, "Shakar", retail="10000.00", stock="20.000")
    calls: list[str] = []
    monkeypatch.setattr(
        "notifications.tasks.enqueue_sale_receipt",
        lambda sale_id: calls.append(str(sale_id)),
    )

    with django_capture_on_commit_callbacks(execute=True):
        linked_sale, _ = create_sale(
            shop,
            owner,
            operation_id=uuid4(),
            customer_id=linked.pk,
            items=[line(product, "1")],
            payments=[{"method": "cash", "amount": Decimal("10000.00")}],
        )
    assert calls == [str(linked_sale.id)]

    calls.clear()
    with django_capture_on_commit_callbacks(execute=True):
        create_sale(
            shop,
            owner,
            operation_id=uuid4(),
            customer_id=plain.pk,
            items=[line(product, "1")],
            payments=[{"method": "cash", "amount": Decimal("10000.00")}],
        )
    assert calls == []


def test_customer_bot_api_link_and_events_are_shop_scoped(settings: Any) -> None:
    settings.CUSTOMER_BOT_TOKEN = "test-token"
    settings.CUSTOMER_BOT_USERNAME = "savdo_os_bot"
    owner, shop = make_tenant("Baraka")
    customer, _ = link_telegram_customer(
        shop,
        telegram_id=777_000_008,
        telegram_username="aziz",
        name="Aziz Karimov",
    )
    CustomerBotEvent.objects.create(
        shop=shop,
        customer=customer,
        kind=CustomerBotEvent.Kind.START,
        status=CustomerBotEvent.Status.LINKED,
        telegram_id=777_000_008,
        telegram_username="aziz",
        telegram_name="Aziz Karimov",
        message="Assalomu alaykum!",
    )
    client = APIClient()
    client.force_authenticate(user=owner)

    link = client.get("/api/v1/customer-bot/link")
    assert link.status_code == 200
    assert link.json()["data"] == {
        "configured": True,
        "username": "savdo_os_bot",
        "url": f"https://t.me/savdo_os_bot?start={shop.id}",
        "linked_customers": 1,
    }

    events = client.get("/api/v1/customer-bot/events?limit=10")
    assert events.status_code == 200
    rows = events.json()["data"]
    assert len(rows) == 1
    assert rows[0]["kind"] == "start"
    assert rows[0]["status"] == "linked"
    assert rows[0]["customer_id"] == str(customer.id)
    assert rows[0]["customer_name"] == "Aziz Karimov"
    assert rows[0]["telegram_username"] == "aziz"
    assert rows[0]["message_preview"] == "Assalomu alaykum!"

    listing = client.get("/api/v1/customers?q=aziz")
    assert listing.status_code == 200
    data = listing.json()["data"]
    assert [row["id"] for row in data] == [str(customer.id)]
    assert data[0]["telegram_id"] == 777_000_008
    assert data[0]["telegram_username"] == "aziz"
    assert data[0]["telegram_linked_at"] is not None

    other_owner, other_shop = make_tenant("Boshqa")
    other_client = APIClient()
    other_client.force_authenticate(user=other_owner)
    other_link = other_client.get("/api/v1/customer-bot/link").json()["data"]
    assert other_link["url"] == f"https://t.me/savdo_os_bot?start={other_shop.id}"
    assert other_link["linked_customers"] == 0
    assert other_client.get("/api/v1/customer-bot/events").json()["data"] == []

    anonymous = APIClient()
    assert anonymous.get("/api/v1/customer-bot/link").status_code == 401
    assert anonymous.get("/api/v1/customer-bot/events").status_code == 401
