"""Auth API: Telegram login, /me, onboarding, refresh rotation, logout."""

from typing import Any

import pytest
from django.core.cache import cache
from django.test import override_settings
from rest_framework.test import APIClient

from accounts.models import Membership, User
from shops.services.create_shop import create_shop_with_owner
from tests.factories import make_user
from tests.telegram import build_init_data

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _fresh_cache() -> None:
    """Throttling and replay protection share the cache; isolate every test."""
    cache.clear()


def _login(client: APIClient, **overrides: Any) -> dict[str, Any]:
    response = client.post(
        "/api/v1/auth/telegram",
        {"init_data": build_init_data(**overrides)},
        format="json",
    )
    assert response.status_code == 200, response.json()
    return response.json()["data"]


def _authenticated(client: APIClient, access: str) -> APIClient:
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
    return client


def test_first_login_creates_user_and_requires_onboarding() -> None:
    client = APIClient()

    data = _login(client)

    assert data["onboarding_required"] is True
    assert data["shop"] is None
    assert data["access"]
    assert data["refresh"]
    assert data["user"]["telegram_id"] == 100_000_001
    assert User.objects.filter(telegram_id=100_000_001).exists()


def test_second_login_reuses_the_same_user() -> None:
    client = APIClient()
    _login(client)

    _login(client, first_name="Vali")

    assert User.objects.filter(telegram_id=100_000_001).count() == 1


def test_invalid_signature_is_initdata_invalid() -> None:
    client = APIClient()
    init_data = build_init_data(bot_token="999:OTHER-TOKEN")

    response = client.post(
        "/api/v1/auth/telegram",
        {"init_data": init_data},
        format="json",
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "initdata_invalid"


def test_missing_init_data_is_a_validation_error() -> None:
    response = APIClient().post("/api/v1/auth/telegram", {}, format="json")

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_me_requires_a_token() -> None:
    response = APIClient().get("/api/v1/me")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "auth_required"


def test_me_returns_user_and_onboarding_flag() -> None:
    client = APIClient()
    data = _login(client)
    _authenticated(client, data["access"])

    response = client.get("/api/v1/me")

    assert response.status_code == 200
    body = response.json()["data"]
    assert body["user"]["id"] == data["user"]["id"]
    assert body["shop"] is None
    assert body["onboarding_required"] is True


def test_shop_onboarding_creates_tenant_once() -> None:
    client = APIClient()
    data = _login(client)
    _authenticated(client, data["access"])

    created = client.post("/api/v1/shop", {"name": "Baraka Savdo"}, format="json")
    assert created.status_code == 201
    shop = created.json()["data"]
    assert shop["name"] == "Baraka Savdo"
    assert shop["role"] == "owner"

    membership = Membership.objects.get(user__telegram_id=100_000_001)
    assert membership.shop.name == "Baraka Savdo"
    assert membership.shop.locations.get().is_default

    duplicate = client.post("/api/v1/shop", {"name": "Ikkinchi"}, format="json")
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "shop_already_owned"

    me = client.get("/api/v1/me")
    assert me.json()["data"]["shop"]["id"] == shop["id"]
    assert me.json()["data"]["onboarding_required"] is False


def test_refresh_rotates_and_rejects_reuse() -> None:
    client = APIClient()
    first = _login(client)

    rotated = client.post(
        "/api/v1/auth/refresh",
        {"refresh": first["refresh"]},
        format="json",
    )
    assert rotated.status_code == 200
    second = rotated.json()["data"]
    assert second["refresh"] != first["refresh"]
    assert second["access"] != first["access"]

    reused = client.post(
        "/api/v1/auth/refresh",
        {"refresh": first["refresh"]},
        format="json",
    )
    assert reused.status_code == 401
    assert reused.json()["error"]["code"] == "auth_expired"


def test_logout_revokes_refresh_tokens() -> None:
    client = APIClient()
    data = _login(client)
    _authenticated(client, data["access"])

    logout = client.post("/api/v1/auth/logout")
    assert logout.status_code == 200
    assert logout.json()["data"]["ok"] is True

    refresh = client.post(
        "/api/v1/auth/refresh",
        {"refresh": data["refresh"]},
        format="json",
    )
    assert refresh.status_code == 401
    assert refresh.json()["error"]["code"] == "auth_expired"


def test_auth_is_rate_limited_per_ip() -> None:
    client = APIClient()
    for _ in range(10):
        _login(client)

    blocked = client.post(
        "/api/v1/auth/telegram",
        {"init_data": build_init_data()},
        format="json",
    )

    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "rate_limited"


def test_auth_methods_report_whether_dev_login_is_enabled() -> None:
    client = APIClient()

    disabled = client.get("/api/v1/auth/methods")
    assert disabled.status_code == 200
    assert disabled.json()["data"] == {"telegram": True, "dev_login_enabled": False}

    with override_settings(DEV_LOGIN_ENABLED=True):
        enabled = client.get("/api/v1/auth/methods")
    assert enabled.status_code == 200
    assert enabled.json()["data"] == {"telegram": True, "dev_login_enabled": True}


def test_dev_login_is_not_available_when_disabled() -> None:
    response = APIClient().post("/api/v1/auth/dev")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"
    assert User.objects.count() == 0


@override_settings(DEV_LOGIN_ENABLED=True)
def test_dev_login_creates_local_user_for_onboarding() -> None:
    client = APIClient()

    response = client.post("/api/v1/auth/dev")

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["onboarding_required"] is True
    assert data["shop"] is None
    assert data["user"]["telegram_id"] == 900_000_001
    assert data["access"]
    assert data["refresh"]
    assert User.objects.filter(telegram_id=900_000_001).count() == 1

    authenticated = _authenticated(APIClient(), data["access"])
    me = authenticated.get("/api/v1/me")
    assert me.status_code == 200
    assert me.json()["data"]["user"]["id"] == data["user"]["id"]


@override_settings(DEV_LOGIN_ENABLED=True)
def test_dev_login_reuses_existing_owner_and_shop() -> None:
    owner = make_user(first_name="Aziz")
    shop = create_shop_with_owner(owner=owner, name="Lokal do'kon")

    response = APIClient().post("/api/v1/auth/dev")

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["user"]["id"] == str(owner.id)
    assert data["shop"]["id"] == str(shop.id)
    assert data["shop"]["name"] == "Lokal do'kon"
    assert data["onboarding_required"] is False
    assert User.objects.count() == 1


@override_settings(DEV_LOGIN_ENABLED=True, DEV_LOGIN_TELEGRAM_ID=777_000_123)
def test_dev_login_can_select_configured_telegram_id() -> None:
    owner = make_user(first_name="Aziz")
    create_shop_with_owner(owner=owner, name="Lokal do'kon")

    response = APIClient().post("/api/v1/auth/dev")

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["user"]["telegram_id"] == 777_000_123
    assert data["shop"] is None
    assert data["onboarding_required"] is True
