"""Health endpoint contract: 200 healthy, 503 degraded, never raises."""

import pytest
from django.test import Client


@pytest.fixture
def healthy(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "core.views.health.payload",
        lambda: ({"status": "ok", "version": "0.1.0", "checks": {"database": {"ok": True}}}, True),
    )


@pytest.fixture
def degraded(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "core.views.health.payload",
        lambda: (
            {"status": "degraded", "version": "0.1.0", "checks": {"database": {"ok": False}}},
            False,
        ),
    )


def test_health_returns_200_when_healthy(client: Client, healthy: None) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    body = response.json()
    assert body["data"]["status"] == "ok"
    assert response["X-Request-ID"].startswith("req_")


def test_health_returns_503_when_degraded(client: Client, degraded: None) -> None:
    response = client.get("/api/v1/health")

    assert response.status_code == 503
    assert response.json()["data"]["status"] == "degraded"


def test_health_is_public(client: Client) -> None:
    """No JWT required: the probe is used by Nginx/uptime checks."""
    response = client.get("/health")

    assert response.status_code in (200, 503)


def test_health_echoes_request_id(client: Client, healthy: None) -> None:
    response = client.get("/health", headers={"X-Request-ID": "req_from_nginx"})

    assert response["X-Request-ID"] == "req_from_nginx"
