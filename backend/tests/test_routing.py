"""Unknown API paths must return the documented JSON envelope, not Django HTML."""

from django.test import Client


def test_unknown_api_path_returns_json_envelope(client: Client) -> None:
    response = client.get("/api/v1/does-not-exist", HTTP_HOST="localhost")

    assert response.status_code == 404
    assert response.headers["Content-Type"].startswith("application/json")

    body = response.json()
    assert body["error"]["code"] == "not_found"
    assert body["error"]["details"]["path"] == "/api/v1/does-not-exist"
    assert body["error"]["request_id"].startswith("req_")


def test_health_still_wins_over_the_catch_all(client: Client, monkeypatch) -> None:
    monkeypatch.setattr(
        "core.views.health.payload",
        lambda: ({"status": "ok", "version": "0.1.0", "checks": {}}, True),
    )

    assert client.get("/api/v1/health").status_code == 200
