"""Sign synthetic Telegram ``initData`` the way Telegram signs the real thing."""

import hashlib
import hmac
import json
import time
import uuid
from typing import Any
from urllib.parse import urlencode

TEST_BOT_TOKEN = "123456:TEST-TOKEN"


def sign_init_data(fields: dict[str, str], *, bot_token: str = TEST_BOT_TOKEN) -> str:
    data_check_string = "\n".join(f"{key}={fields[key]}" for key in sorted(fields))
    secret_key = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    digest = hmac.new(secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()
    return urlencode({**fields, "hash": digest})


def build_init_data(
    *,
    user_id: int = 100_000_001,
    first_name: str = "Ali",
    last_name: str = "Valiyev",
    language_code: str = "uz",
    auth_date: int | None = None,
    bot_token: str = TEST_BOT_TOKEN,
    extra: dict[str, Any] | None = None,
) -> str:
    user = {
        "id": user_id,
        "first_name": first_name,
        "last_name": last_name,
        "language_code": language_code,
    }
    fields = {
        "auth_date": str(auth_date if auth_date is not None else int(time.time())),
        "query_id": uuid.uuid4().hex,
        "user": json.dumps(user, separators=(",", ":")),
    }
    if extra:
        fields.update({key: str(value) for key, value in extra.items()})
    return sign_init_data(fields, bot_token=bot_token)
