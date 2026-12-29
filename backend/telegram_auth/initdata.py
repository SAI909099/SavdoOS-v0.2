"""Telegram Mini App ``initData`` verification.

Contract: docs/SECURITY.md §1. Failures map to the stable ``initdata_invalid`` code.
The algorithm is Telegram's documented HMAC scheme:

    secret_key = HMAC_SHA256(key="WebAppData", msg=bot_token)
    digest     = HMAC_SHA256(key=secret_key, msg=data_check_string)

``data_check_string`` is every received field except ``hash``, sorted by key, joined
with ``\\n`` as ``key=value``. Values are the URL-decoded ones.
"""

import hashlib
import hmac
import json
import time
from dataclasses import dataclass
from typing import Any
from urllib.parse import parse_qsl

from django.core.cache import cache

from core.errors import DomainError

MAX_AGE_SECONDS = 300
MAX_FUTURE_SKEW_SECONDS = 30
REPLAY_TTL_SECONDS = 600


class InvalidInitData(DomainError):
    code = "initdata_invalid"
    http_status = 401
    default_message = "Telegram ma'lumotlari tasdiqlanmadi"


@dataclass(frozen=True)
class TelegramUser:
    id: int
    first_name: str
    last_name: str = ""
    username: str = ""
    language_code: str = ""
    is_premium: bool = False

    @property
    def full_name(self) -> str:
        return " ".join(part for part in (self.first_name, self.last_name) if part)


def verify_init_data(
    init_data: str,
    *,
    bot_token: str,
    now: int | None = None,
) -> TelegramUser:
    """Return the signed Telegram user or raise ``InvalidInitData``."""
    if not bot_token:
        raise InvalidInitData("Telegram bot token sozlanmagan")
    if not init_data:
        raise InvalidInitData()

    pairs = parse_qsl(init_data, keep_blank_values=True)
    keys = [key for key, _ in pairs]
    if not pairs or len(keys) != len(set(keys)):
        raise InvalidInitData()

    data = dict(pairs)
    provided_hash = data.pop("hash", "")
    if not provided_hash:
        raise InvalidInitData()

    data_check_string = "\n".join(f"{key}={data[key]}" for key in sorted(data))
    secret_key = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    expected_hash = hmac.new(
        secret_key,
        data_check_string.encode(),
        hashlib.sha256,
    ).hexdigest()

    if not hmac.compare_digest(expected_hash, provided_hash):
        raise InvalidInitData()

    auth_date = _parse_auth_date(data.get("auth_date"))
    current_time = now if now is not None else int(time.time())
    if auth_date > current_time + MAX_FUTURE_SKEW_SECONDS:
        raise InvalidInitData("Telegram sessiyasi noto'g'ri")
    if current_time - auth_date > MAX_AGE_SECONDS:
        raise InvalidInitData("Telegram sessiyasi eskirgan")

    # Signature and age are valid, so the hash is unique to this payload.
    if not cache.add(f"tg:initdata:{provided_hash}", "1", timeout=REPLAY_TTL_SECONDS):
        raise InvalidInitData("Telegram sessiyasi qayta ishlatildi")

    return _parse_user(data.get("user"))


def _parse_auth_date(raw: str | None) -> int:
    if raw is None:
        raise InvalidInitData()
    try:
        return int(raw)
    except (TypeError, ValueError):
        raise InvalidInitData() from None


def _parse_user(raw: str | None) -> TelegramUser:
    if not raw:
        raise InvalidInitData()

    try:
        payload: Any = json.loads(raw)
    except (TypeError, ValueError):
        raise InvalidInitData() from None

    if not isinstance(payload, dict):
        raise InvalidInitData()

    user_id = payload.get("id")
    if not isinstance(user_id, int) or isinstance(user_id, bool):
        raise InvalidInitData()

    first_name = payload.get("first_name")
    if not isinstance(first_name, str) or not first_name:
        raise InvalidInitData()

    last_name = payload.get("last_name")
    username = payload.get("username")
    language_code = payload.get("language_code")
    is_premium = payload.get("is_premium")

    return TelegramUser(
        id=user_id,
        first_name=first_name,
        last_name=last_name if isinstance(last_name, str) else "",
        username=username if isinstance(username, str) else "",
        language_code=language_code if isinstance(language_code, str) else "",
        is_premium=is_premium if isinstance(is_premium, bool) else False,
    )
