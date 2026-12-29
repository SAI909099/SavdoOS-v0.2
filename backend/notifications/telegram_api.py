"""Minimal Telegram Bot API client for the customer-facing bot.

Uses only the standard library so the project needs no new dependency. Errors are
sanitised: the request URL contains the bot token, so it must never appear in
exception messages, logs or API responses.
"""

import json
import logging
import secrets
import urllib.error
import urllib.request
from collections.abc import Mapping
from typing import Any

from django.conf import settings

logger = logging.getLogger(__name__)

FilePart = tuple[str, bytes, str]  # filename, content, content type


class TelegramApiError(Exception):
    def __init__(self, message: str, *, code: int | str | None = None) -> None:
        self.message = message
        self.code = code
        super().__init__(message)


def _token() -> str:
    token = (settings.CUSTOMER_BOT_TOKEN or "").strip()
    if not token:
        raise TelegramApiError("Mijoz bot tokeni sozlanmagan", code="not_configured")
    return token


def _multipart(
    fields: Mapping[str, Any],
    files: Mapping[str, FilePart],
) -> tuple[bytes, str]:
    boundary = f"----SavdoOS{secrets.token_hex(16)}"
    chunks: list[bytes] = []
    for name, value in fields.items():
        if value is None:
            continue
        if isinstance(value, bool):
            text = "true" if value else "false"
        elif isinstance(value, (dict, list)):
            text = json.dumps(value, ensure_ascii=False)
        else:
            text = str(value)
        chunks.append(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n'.encode()
        )
        chunks.append(text.encode("utf-8"))
        chunks.append(b"\r\n")
    for name, (filename, content, content_type) in files.items():
        safe_filename = (
            filename.replace("\\", "_").replace('"', "_").replace("\r", "").replace("\n", "")
        )
        safe_content_type = (
            content_type.replace("\r", "").replace("\n", "") or "application/octet-stream"
        )
        chunks.append(
            (
                f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"; '
                f'filename="{safe_filename}"\r\n'
                f"Content-Type: {safe_content_type}\r\n\r\n"
            ).encode()
        )
        chunks.append(content)
        chunks.append(b"\r\n")
    chunks.append(f"--{boundary}--\r\n".encode())
    return b"".join(chunks), f"multipart/form-data; boundary={boundary}"


def call_api(
    method: str,
    payload: dict[str, Any] | None = None,
    *,
    files: Mapping[str, FilePart] | None = None,
    timeout: float = 20,
) -> Any:
    token = _token()
    url = f"https://api.telegram.org/bot{token}/{method}"
    if files:
        data, content_type = _multipart(payload or {}, files)
    else:
        data = json.dumps(payload or {}).encode("utf-8")
        content_type = "application/json"
    request = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": content_type},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        description = f"HTTP {exc.code}"
        error_code: int | str | None = exc.code
        try:
            body: Any = json.loads(exc.read().decode("utf-8"))
        except Exception:
            body = None
        if isinstance(body, dict):
            description = str(body.get("description") or description)
            error_code = body.get("error_code", error_code)
        raise TelegramApiError(description, code=error_code) from None
    except (urllib.error.URLError, TimeoutError, OSError):
        raise TelegramApiError("Telegram bilan aloqa yo'q", code="network") from None
    except Exception:
        raise TelegramApiError("Telegram so'rovi bajarilmadi", code="request") from None

    try:
        parsed: Any = json.loads(raw)
    except (TypeError, ValueError):
        raise TelegramApiError("Telegram javobi noto'g'ri", code="bad_response") from None
    if not isinstance(parsed, dict) or not parsed.get("ok"):
        description = (
            str(parsed.get("description"))
            if isinstance(parsed, dict) and parsed.get("description")
            else "Telegram xatosi"
        )
        error_code = parsed.get("error_code") if isinstance(parsed, dict) else None
        raise TelegramApiError(description, code=error_code)
    return parsed.get("result")


def get_me() -> dict[str, Any]:
    result = call_api("getMe")
    return result if isinstance(result, dict) else {}


def delete_webhook(*, drop_pending_updates: bool = False) -> Any:
    return call_api(
        "deleteWebhook",
        {"drop_pending_updates": drop_pending_updates},
    )


def get_updates(
    *,
    offset: int | None = None,
    timeout: int = 25,
    limit: int = 100,
) -> list[dict[str, Any]]:
    payload: dict[str, Any] = {
        "timeout": timeout,
        "limit": limit,
        "allowed_updates": ["message"],
    }
    if offset is not None:
        payload["offset"] = offset
    result = call_api("getUpdates", payload, timeout=float(timeout) + 15)
    if not isinstance(result, list):
        return []
    return [update for update in result if isinstance(update, dict)]


def send_message(
    chat_id: int | str,
    text: str,
    *,
    reply_markup: dict[str, Any] | None = None,
    parse_mode: str | None = None,
) -> Any:
    payload: dict[str, Any] = {
        "chat_id": chat_id,
        "text": text[:4096],
        "disable_web_page_preview": True,
    }
    if parse_mode:
        payload["parse_mode"] = parse_mode
    if reply_markup:
        payload["reply_markup"] = reply_markup
    return call_api("sendMessage", payload)


def send_photo(
    chat_id: int | str,
    *,
    photo: FilePart,
    caption: str | None = None,
    parse_mode: str | None = None,
    timeout: float = 30,
) -> Any:
    payload: dict[str, Any] = {"chat_id": chat_id}
    if caption:
        payload["caption"] = caption[:1024]
    if parse_mode:
        payload["parse_mode"] = parse_mode
    return call_api("sendPhoto", payload, files={"photo": photo}, timeout=timeout)


def send_media_group(
    chat_id: int | str,
    *,
    media: list[dict[str, Any]],
    files: Mapping[str, FilePart],
    timeout: float = 30,
) -> Any:
    return call_api(
        "sendMediaGroup",
        {"chat_id": chat_id, "media": media},
        files=files,
        timeout=timeout,
    )
