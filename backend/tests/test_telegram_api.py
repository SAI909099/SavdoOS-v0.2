"""Telegram Bot API transport: multipart photo uploads without real network calls."""

import io
from typing import Any

from notifications import telegram_api


def _capture_requests(
    monkeypatch: Any,
    response: bytes = b'{"ok": true, "result": {}}',
) -> list[tuple[Any, float]]:
    requests: list[tuple[Any, float]] = []

    def fake_urlopen(request: Any, timeout: float) -> io.BytesIO:
        requests.append((request, timeout))
        return io.BytesIO(response)

    monkeypatch.setattr(telegram_api.urllib.request, "urlopen", fake_urlopen)
    return requests


def test_send_photo_uploads_the_file_as_multipart(settings: Any, monkeypatch: Any) -> None:
    settings.CUSTOMER_BOT_TOKEN = "test-customer-bot-token"
    requests = _capture_requests(monkeypatch)

    telegram_api.send_photo(
        777,
        photo=("photo1.png", b"\x89PNG\r\n\x1a\n-body", "image/png"),
        caption="<b>Shakar</b>",
        parse_mode="HTML",
    )

    assert len(requests) == 1
    request, _timeout = requests[0]
    assert request.full_url.endswith("/sendPhoto")
    assert request.get_method() == "POST"
    content_type = request.get_header("Content-type") or ""
    assert content_type.startswith("multipart/form-data; boundary=")
    body = request.data
    assert b'name="chat_id"' in body
    assert b"777" in body
    assert b'name="photo"; filename="photo1.png"' in body
    assert b"Content-Type: image/png" in body
    assert b"\x89PNG\r\n\x1a\n-body" in body
    assert b'name="caption"' in body
    assert b"<b>Shakar</b>" in body
    assert b'name="parse_mode"' in body
    assert b"HTML" in body


def test_send_media_group_attaches_each_photo(settings: Any, monkeypatch: Any) -> None:
    settings.CUSTOMER_BOT_TOKEN = "test-customer-bot-token"
    requests = _capture_requests(monkeypatch, b'{"ok": true, "result": []}')
    media = [
        {
            "type": "photo",
            "media": "attach://photo0",
            "caption": "<b>Shakar</b>",
            "parse_mode": "HTML",
        },
        {
            "type": "photo",
            "media": "attach://photo1",
            "caption": "<b>Tuz</b>",
            "parse_mode": "HTML",
        },
    ]

    telegram_api.send_media_group(
        888,
        media=media,
        files={
            "photo0": ("photo1.png", b"one", "image/png"),
            "photo1": ("photo2.jpg", b"two", "image/jpeg"),
        },
    )

    assert len(requests) == 1
    request, _timeout = requests[0]
    assert request.full_url.endswith("/sendMediaGroup")
    content_type = request.get_header("Content-type") or ""
    assert content_type.startswith("multipart/form-data; boundary=")
    body = request.data
    assert b'name="media"' in body
    assert b"attach://photo0" in body
    assert b"attach://photo1" in body
    assert b'name="photo0"; filename="photo1.png"' in body
    assert b'name="photo1"; filename="photo2.jpg"' in body
    assert b"Content-Type: image/jpeg" in body
    assert b"one" in body
    assert b"two" in body
