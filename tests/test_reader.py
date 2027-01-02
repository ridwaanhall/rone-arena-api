"""`rone-arena-reader`: the private Worker behind `edge/`, and what the terms promise about its limits."""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

from fastapi.testclient import TestClient
from starlette.requests import Request

from app.core import config
from app.main import app

client = TestClient(app)
CALCULATOR = "/api/addon/win-rate-calculator?match-now=100&wr-now=50&wr-future=60"
ROOT = Path(__file__).resolve().parent.parent


def test_the_reader_answers_the_calculators_and_leagues_and_has_no_pages() -> None:
    from app.reader import app as reader

    private = TestClient(reader)
    assert private.get(CALCULATOR).json() == client.get(CALCULATOR).json()
    assert private.get("/api/esports/xx/schedule").status_code == client.get("/api/esports/xx/schedule").status_code
    assert private.get("/api/addon/win-rate-calculator").json()["code"] == "VALIDATION_ERROR"
    for path in ("/", "/docs", "/api/docs", "/openapi.json"):
        assert private.get(path).status_code == 404, path


def test_the_reader_never_loads_the_website() -> None:
    code = "import sys, app.reader; print([name for name in sys.modules if name.startswith(('app.web', 'jinja2', 'httpx', 'cryptography'))])"
    found = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True, env={**os.environ, "PYTHONPATH": str(ROOT / "src")})
    assert found.stdout.strip() == "[]"


def test_game_collector_matches_local_routes_and_blocks_private_addresses(monkeypatch) -> None:
    from app import reader
    from app.utils.client_ip import get_bound_client_ip

    private = TestClient(reader.app)
    expected = {path for path in app.openapi()["paths"] if path.startswith(("/api/heroes", "/api/academy"))}
    assert len(expected) == 37 and expected <= reader.app.openapi()["paths"].keys()
    monkeypatch.setattr(config, "IS_READER", True)
    monkeypatch.setattr(reader, "_private_values", lambda: (b"private.test",))
    result = {"code": 0, "data": {"records": [{"data": {"hero_id": 1}}]}}

    def fetch(*args, **kwargs):
        assert get_bound_client_ip() is None
        return result

    monkeypatch.setattr("app.api.routers.heroes.fetch_hero_post", fetch)
    monkeypatch.setattr("app.api.routers.academy.fetch_academy_post", fetch)
    for path in ["/api/heroes?size=1", "/api/academy/roles?size=1"]:
        result["message"] = "OK"
        assert private.get(path, headers={"cf-connecting-ip": "36.80.5.9"}).json() == client.get(path).json()
        result["message"] = "https://PRIVATE.test/secret"
        refused = private.get(path)
        assert refused.status_code == 502 and "private.test" not in refused.text.lower()


def test_the_daily_limits_in_the_terms_are_the_ones_the_worker_starts_with() -> None:
    migration = (ROOT / "edge" / "migrations" / "0008_no_key_share.sql").read_text(encoding="utf-8")
    without_key = int(re.search(r"daily_limit = (\d+)", migration)[1])
    default = int(re.search(r'form\.limit \?\? "(\d+)"', (ROOT / "edge" / "admin" / "pages.js").read_text(encoding="utf-8"))[1])
    english = (ROOT / "HOSTED_API_TERMS.md").read_text(encoding="utf-8")
    indonesian = (ROOT / "HOSTED_API_TERMS.id.md").read_text(encoding="utf-8")
    assert f"{default:,} requests a day" in english and f"{without_key:,} requests a day" in english
    assert f"{default:,}".replace(",", ".") + " permintaan per hari" in indonesian
    assert f"{without_key:,}".replace(",", ".") + " permintaan per hari" in indonesian


def test_the_admins_switch_turns_player_endpoints_on_only_on_the_reader(monkeypatch) -> None:
    from app.api.dependencies import require_game_server
    from app.core.exceptions import AppError

    def passes(reader: bool, sent: bytes) -> bool:
        monkeypatch.setattr(config, "IS_READER", reader)
        monkeypatch.setattr(config, "USE_GAME_SERVER", False)
        try:
            require_game_server(Request({"type": "http", "headers": [(b"x-rone-game-server", sent)]}))
        except AppError as error:
            assert error.code == "USER_ENDPOINT_NOT_AVAILABLE"
            return False
        return True

    assert passes(True, b"on")
    assert not passes(True, b"off")
    assert not passes(False, b"on")
