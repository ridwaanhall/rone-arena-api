"""`USE_GAME_SERVER=false`: the player endpoints stay in place, but answer without calling the game's server."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.core import config, http
from app.main import app

client = TestClient(app)

USER_CALLS = [
    (method.upper(), path.replace("{match_id}", "1").replace("{hero_identifier}", "miya"))
    for path, operations in app.openapi()["paths"].items()
    if path.startswith("/api/user/")
    for method in operations
]


@pytest.fixture
def no_calls(monkeypatch):
    """Fail on any call that leaves the app."""

    def refuse(*args, **kwargs):
        raise AssertionError("called the game's server")

    monkeypatch.setattr(http, "request_json", refuse)
    for name in ("fetch_user_post", "fetch_user_actgateway", "fetch_user_actgateway_post"):
        monkeypatch.setattr(f"app.api.routers.user.{name}", refuse)


def test_every_player_endpoint_is_covered() -> None:
    assert len(USER_CALLS) == 13


@pytest.mark.parametrize(("method", "path"), USER_CALLS)
@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer placeholder"}])
def test_player_endpoints_answer_not_available_when_off(monkeypatch, no_calls, method, path, headers) -> None:
    monkeypatch.setattr(config, "USE_GAME_SERVER", False)
    response = client.request(method, path, headers=headers)
    assert response.status_code == 503
    body = response.json()
    assert body["code"] == "USER_ENDPOINT_NOT_AVAILABLE"
    assert "not available" in body["message"]
    assert "public" not in response.headers.get("cache-control", "")


def test_player_endpoints_work_as_before_when_on(monkeypatch) -> None:
    monkeypatch.setattr(config, "USE_GAME_SERVER", True)
    assert client.get("/api/user/info").status_code == 401


def test_other_endpoints_are_untouched_when_off(monkeypatch) -> None:
    monkeypatch.setattr(config, "USE_GAME_SERVER", False)
    assert client.get("/api").status_code == 200
    calculator = client.get("/api/addon/win-rate-calculator", params={"match-now": 100, "wr-now": 50, "wr-future": 60})
    assert calculator.status_code == 200


def test_deployments_keep_the_setting_off() -> None:
    from pathlib import Path

    wrangler = (Path(__file__).resolve().parent.parent / "wrangler.jsonc").read_text(encoding="utf-8")
    assert wrangler.count('"USE_GAME_SERVER": "false"') == 1
