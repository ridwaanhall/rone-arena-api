from __future__ import annotations

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

from app.core.cache_headers import PUBLIC_CACHE_CONTROL, PublicCacheHeaders
from app.main import app as real_app

app = FastAPI()
app.add_middleware(PublicCacheHeaders)


@app.get("/api/heroes/rank")
@app.get("/api/academy/equipment")
@app.get("/api/esports/id/schedule")
@app.get("/api/user/me")
@app.get("/api/addon/ip")
def ok() -> dict[str, str]:
    return {"ok": "yes"}


@app.get("/api/heroes/missing")
def missing() -> JSONResponse:
    return JSONResponse({"error": "no"}, status_code=404)


@app.get("/api/heroes/own")
def own() -> JSONResponse:
    return JSONResponse({"ok": "yes"}, headers={"Cache-Control": "no-store"})


@app.post("/api/esports/id/standings/simulate")
def simulate() -> dict[str, str]:
    return {"ok": "yes"}


client = TestClient(app)


def test_public_answers_can_be_cached() -> None:
    for path in ("/api/heroes/rank?days=7", "/api/esports/id/schedule"):
        assert client.get(path).headers["cache-control"] == PUBLIC_CACHE_CONTROL
    # Patch-only reference data is kept 6 hours.
    from app.core.cache_headers import REFERENCE_CACHE_CONTROL

    assert client.get("/api/academy/equipment").headers["cache-control"] == REFERENCE_CACHE_CONTROL


def test_personal_and_per_visitor_answers_are_kept_private() -> None:
    """Workers Cache keeps a 200 that says nothing about caching for 2 hours, so these must say private."""
    assert client.get("/api/user/me").headers["cache-control"] == "private"
    assert client.get("/api/addon/ip").headers["cache-control"] == "private"
    assert client.get("/api/heroes/rank", headers={"Authorization": "Bearer x"}).headers["cache-control"] == "private"
    assert client.get("/api/heroes/rank", headers={"Cookie": "session=x"}).headers["cache-control"] == "private"


def test_a_shared_answer_is_readable_from_every_site() -> None:
    """One stored copy serves every caller, and the first one may have sent no Origin."""
    for headers in ({}, {"Origin": "https://example.com"}):
        assert client.get("/api/heroes/rank", headers=headers).headers["access-control-allow-origin"] == "*"
    assert "access-control-allow-origin" not in client.get("/api/user/me").headers


def test_errors_and_posts_are_private_and_own_policies_are_kept() -> None:
    assert client.get("/api/heroes/missing").headers["cache-control"] == "private"
    assert client.post("/api/esports/id/standings/simulate").headers["cache-control"] == "private"
    assert client.get("/api/heroes/own").headers["cache-control"] == "no-store"


def test_the_app_uses_it() -> None:
    assert any(m.cls is PublicCacheHeaders for m in real_app.user_middleware)


def test_reference_data_is_kept_six_hours_and_statistics_five_minutes() -> None:
    """Patch-only data (items, emblems, spells, roles, ranks, hero list, positions) is cached 6 hours, in Workers Cache
    and in browsers; hero statistics keep 5 minutes."""
    from app.core.cache_headers import REFERENCE_MAX_AGE, public_cache_control

    for path in ("/api/academy/equipment", "/api/academy/equipment/expanded", "/api/academy/emblems",
                 "/api/academy/spells", "/api/academy/roles", "/api/academy/ranks", "/api/academy/ranks/5",
                 "/api/heroes", "/api/heroes/", "/api/heroes/positions"):
        assert f"max-age={REFERENCE_MAX_AGE}" in public_cache_control(path), path
    for path in ("/api/heroes/rank", "/api/heroes/1", "/api/heroes/1/counters", "/api/academy/heroes/1/builds", "/api/esports/id/schedule"):
        assert "max-age=300" in public_cache_control(path), path
