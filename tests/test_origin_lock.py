"""`ORIGIN_KEY`: once set, data calls are answered only for the public Worker (`edge/`), which sends the same key."""
from __future__ import annotations

import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from starlette.requests import Request

from app.core import config
from app.main import app

client = TestClient(app)
CALCULATOR = "/api/addon/win-rate-calculator?match-now=100&wr-now=50&wr-future=60"
ROOT = Path(__file__).resolve().parent.parent


def test_without_a_key_nothing_changes(monkeypatch) -> None:
    monkeypatch.setattr(config, "ORIGIN_KEY", "")
    assert client.get(CALCULATOR).status_code == 200


@pytest.mark.parametrize("headers", [{}, {"X-Rone-Origin-Key": "wrong"}, {"X-Rone-Origin-Key": "é".encode()}])
def test_a_direct_call_is_sent_to_the_public_address(monkeypatch, headers) -> None:
    monkeypatch.setattr(config, "ORIGIN_KEY", "shared")
    response = client.get(CALCULATOR, headers=headers)
    assert response.status_code == 403
    body = response.json()
    assert body["code"] == "USE_PUBLIC_ADDRESS"
    assert config.API_URL.rstrip("/") in body["message"] or config.BASE_URL.rstrip("/") in body["message"]
    assert "public" not in response.headers.get("cache-control", "")


def test_the_public_worker_is_answered(monkeypatch) -> None:
    monkeypatch.setattr(config, "ORIGIN_KEY", "shared")
    assert client.get(CALCULATOR, headers={"X-Rone-Origin-Key": "shared"}).status_code == 200


@pytest.mark.parametrize("path", ["/api", "/api/buckme", "/api/openapi.json", "/", "/docs"])
def test_pages_and_open_paths_stay_open(monkeypatch, path) -> None:
    monkeypatch.setattr(config, "ORIGIN_KEY", "shared")
    assert client.get(path).status_code == 200


def test_the_daily_limits_in_the_terms_are_the_ones_the_worker_starts_with() -> None:
    migration = (ROOT / "edge" / "migrations" / "0002_apps.sql").read_text(encoding="utf-8")
    without_key = int(re.search(r"'no-key', 1, (\d+)", migration)[1])
    default = int(re.search(r'form\.limit \?\? "(\d+)"', (ROOT / "edge" / "admin" / "pages.js").read_text(encoding="utf-8"))[1])
    english = (ROOT / "HOSTED_API_TERMS.md").read_text(encoding="utf-8")
    indonesian = (ROOT / "HOSTED_API_TERMS.id.md").read_text(encoding="utf-8")
    assert f"{default:,} requests a day" in english and f"{without_key:,} requests a day" in english
    assert f"{default:,}".replace(",", ".") + " permintaan per hari" in indonesian
    assert f"{without_key:,}".replace(",", ".") + " permintaan per hari" in indonesian


def test_the_admins_switch_turns_player_endpoints_on_only_for_the_worker(monkeypatch) -> None:
    from app.api.dependencies import require_game_server
    from app.core.exceptions import AppError

    def passes(key: str, sent: str) -> bool:
        monkeypatch.setattr(config, "ORIGIN_KEY", key)
        monkeypatch.setattr(config, "USE_GAME_SERVER", False)
        try:
            require_game_server(Request({"type": "http", "headers": [(b"x-rone-game-server", b"on"), (b"x-rone-origin-key", sent.encode())]}))
        except AppError as error:
            assert error.code == "USER_ENDPOINT_NOT_AVAILABLE"
            return False
        return True

    assert passes("shared", "shared")
    assert not passes("shared", "wrong")
    assert not passes("", "")
