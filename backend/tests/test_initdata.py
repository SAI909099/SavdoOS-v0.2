"""initData verification contract: signature, freshness, replay, payload shape."""

import time
from urllib.parse import parse_qsl, urlencode

import pytest

from telegram_auth.initdata import (
    MAX_AGE_SECONDS,
    MAX_FUTURE_SKEW_SECONDS,
    InvalidInitData,
    verify_init_data,
)
from tests.telegram import TEST_BOT_TOKEN, build_init_data, sign_init_data


def _replace_field(init_data: str, key: str, value: str) -> str:
    fields = dict(parse_qsl(init_data))
    fields[key] = value
    return urlencode(fields)


def test_valid_init_data_returns_user() -> None:
    telegram_user = verify_init_data(build_init_data(), bot_token=TEST_BOT_TOKEN)

    assert telegram_user.id == 100_000_001
    assert telegram_user.full_name == "Ali Valiyev"
    assert telegram_user.language_code == "uz"


def test_wrong_bot_token_is_rejected() -> None:
    signed_with_other_bot = build_init_data(bot_token="999:OTHER-TOKEN")

    with pytest.raises(InvalidInitData):
        verify_init_data(signed_with_other_bot, bot_token=TEST_BOT_TOKEN)


def test_tampered_field_is_rejected() -> None:
    tampered = _replace_field(
        build_init_data(),
        "user",
        '{"id":1,"first_name":"Hacker"}',
    )

    with pytest.raises(InvalidInitData):
        verify_init_data(tampered, bot_token=TEST_BOT_TOKEN)


def test_expired_init_data_is_rejected() -> None:
    now = int(time.time())
    stale = build_init_data(auth_date=now - MAX_AGE_SECONDS - 1)

    with pytest.raises(InvalidInitData, match="eskirgan"):
        verify_init_data(stale, bot_token=TEST_BOT_TOKEN, now=now)


def test_future_auth_date_is_rejected() -> None:
    now = int(time.time())
    future = build_init_data(auth_date=now + MAX_FUTURE_SKEW_SECONDS + 1)

    with pytest.raises(InvalidInitData, match="noto'g'ri"):
        verify_init_data(future, bot_token=TEST_BOT_TOKEN, now=now)


def test_replay_is_rejected() -> None:
    init_data = build_init_data()
    verify_init_data(init_data, bot_token=TEST_BOT_TOKEN)

    with pytest.raises(InvalidInitData, match="qayta ishlatildi"):
        verify_init_data(init_data, bot_token=TEST_BOT_TOKEN)


def test_blank_init_data_is_rejected() -> None:
    with pytest.raises(InvalidInitData):
        verify_init_data("", bot_token=TEST_BOT_TOKEN)


def test_missing_hash_is_rejected() -> None:
    fields = {"auth_date": str(int(time.time())), "query_id": "x"}

    with pytest.raises(InvalidInitData):
        verify_init_data(urlencode(fields), bot_token=TEST_BOT_TOKEN)


def test_duplicate_keys_are_rejected() -> None:
    init_data = build_init_data()

    with pytest.raises(InvalidInitData):
        verify_init_data(f"{init_data}&hash=duplicate", bot_token=TEST_BOT_TOKEN)


def test_malformed_user_json_is_rejected() -> None:
    fields = {
        "auth_date": str(int(time.time())),
        "query_id": "x",
        "user": "not-json",
    }

    with pytest.raises(InvalidInitData):
        verify_init_data(sign_init_data(fields), bot_token=TEST_BOT_TOKEN)


def test_missing_bot_token_configuration_is_rejected() -> None:
    with pytest.raises(InvalidInitData, match="sozlanmagan"):
        verify_init_data(build_init_data(), bot_token="")
