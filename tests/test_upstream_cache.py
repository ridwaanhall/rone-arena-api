from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.cache_headers import PublicCacheHeaders
from app.core.exceptions import AppError
from app.core.upstream_cache import UpstreamCache, _mark_stale, upstream_cache
from app.main import app as real_app

RATE_LIMITED = AppError(status_code=429, code="UPSTREAM_RATE_LIMITED", message="limited")
UPSTREAM_DOWN = AppError(status_code=502, code="UPSTREAM_REQUEST_FAILED", message="down")
NOT_FOUND = AppError(status_code=404, code="UPSTREAM_REQUEST_FAILED", message="missing")
EMPTY_PAGE = {"code": 0, "message": "OK", "data": {"records": [], "total": 0}}


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


class Upstream:
    """A stand-in for the game server: answers from a script, counting calls."""

    def __init__(self, *answers: object) -> None:
        self.answers = list(answers)
        self.calls = 0

    def __call__(self) -> object:
        self.calls += 1
        answer = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(answer, Exception):
            raise answer
        return answer


def _cache(clock: Clock, **kwargs) -> UpstreamCache:
    return UpstreamCache(fresh_seconds=600, stale_seconds=86400, backoff_seconds=60, clock=clock, **kwargs)


def test_a_fresh_answer_is_reused_without_calling_the_game_server() -> None:
    clock, upstream = Clock(), Upstream({"code": 0, "data": 1})
    cache = _cache(clock)

    assert cache.get("k", upstream) == {"code": 0, "data": 1}
    clock.now += 599
    assert cache.get("k", upstream) == {"code": 0, "data": 1}
    assert upstream.calls == 1


def test_an_old_answer_is_fetched_again() -> None:
    clock, upstream = Clock(), Upstream({"code": 0, "data": 1}, {"code": 0, "data": 2})
    cache = _cache(clock)

    cache.get("k", upstream)
    clock.now += 601
    assert cache.get("k", upstream) == {"code": 0, "data": 2}
    assert upstream.calls == 2


def test_keys_are_kept_apart() -> None:
    cache = _cache(Clock())

    assert cache.get(("hero", 1, "en"), lambda: {"code": 0, "id": 1})["id"] == 1
    assert cache.get(("hero", 1, "id"), lambda: {"code": 0, "id": 2})["id"] == 2


@pytest.mark.parametrize("failure", [RATE_LIMITED, UPSTREAM_DOWN])
def test_the_last_good_answer_stands_in_when_the_game_server_fails(failure: AppError) -> None:
    clock, upstream = Clock(), Upstream({"code": 0, "data": "old"}, failure)
    cache = _cache(clock)

    cache.get("k", upstream)
    clock.now += 3 * 3600
    assert cache.get("k", upstream) == {"code": 0, "data": "old"}


def test_no_stand_in_after_a_day() -> None:
    clock = Clock()
    cache = _cache(clock)
    cache.get("k", lambda: {"code": 0})
    clock.now += 86401

    with pytest.raises(AppError) as caught:
        cache.get("k", Upstream(RATE_LIMITED))
    assert caught.value.status_code == 429


def test_no_stand_in_for_a_client_error() -> None:
    clock = Clock()
    cache = _cache(clock)
    cache.get("k", lambda: {"code": 0})
    clock.now += 601

    with pytest.raises(AppError) as caught:
        cache.get("k", Upstream(NOT_FOUND))
    assert caught.value.status_code == 404


def test_without_an_earlier_answer_the_failure_is_reported() -> None:
    with pytest.raises(AppError) as caught:
        _cache(Clock()).get("k", Upstream(RATE_LIMITED))
    assert caught.value.code == "UPSTREAM_RATE_LIMITED"


def test_after_a_block_the_game_server_is_left_alone_for_a_minute() -> None:
    clock = Clock()
    cache = _cache(clock)
    cache.get("a", lambda: {"code": 0, "v": "a"})
    cache.get("b", lambda: {"code": 0, "v": "b"})
    clock.now += 601

    blocked = Upstream(RATE_LIMITED)
    assert cache.get("a", blocked)["v"] == "a"
    assert cache.get("b", blocked)["v"] == "b"  # served stale without asking
    assert blocked.calls == 1

    clock.now += 61
    recovered = Upstream({"code": 0, "v": "new"})
    assert cache.get("b", recovered)["v"] == "new"
    assert recovered.calls == 1


def test_error_answers_sent_with_http_200_are_never_kept() -> None:
    upstream = Upstream({"code": -1, "msg": "bad"}, {"code": 0, "data": "good"})
    cache = _cache(Clock())

    assert cache.get("k", upstream) == {"code": -1, "msg": "bad"}
    assert cache.get("k", upstream) == {"code": 0, "data": "good"}
    assert len(cache) == 1


def test_the_least_recently_used_answer_is_dropped_first() -> None:
    cache = _cache(Clock(), max_entries=2)
    cache.get("a", lambda: {"code": 0})
    cache.get("b", lambda: {"code": 0})
    cache.get("a", lambda: {"code": 0})  # a is now the most recent
    cache.get("c", lambda: {"code": 0})

    assert len(cache) == 2
    again = Upstream({"code": 0})
    cache.get("a", again)
    assert again.calls == 0
    cache.get("b", again)
    assert again.calls == 1


def test_hero_requests_reach_the_game_server_once(monkeypatch) -> None:
    upstream = Upstream(EMPTY_PAGE)
    monkeypatch.setattr("app.services.source.request_json", lambda **_: upstream())
    client = TestClient(real_app)

    first = client.get("/api/heroes/wallpapers")
    second = client.get("/api/heroes/wallpapers")
    other_page = client.get("/api/heroes/wallpapers", params={"index": 2})

    assert first.status_code == second.status_code == other_page.status_code == 200
    assert second.json() == first.json()
    assert upstream.calls == 2


def test_a_stale_answer_is_labelled(monkeypatch) -> None:
    upstream = Upstream(EMPTY_PAGE, RATE_LIMITED)
    monkeypatch.setattr("app.services.source.request_json", lambda **_: upstream())
    client = TestClient(real_app)

    fresh = client.get("/api/heroes/wallpapers")
    assert "x-rone-upstream-cache" not in fresh.headers

    monkeypatch.setattr(upstream_cache, "fresh_seconds", 0)
    stale = client.get("/api/heroes/wallpapers")
    assert stale.status_code == 200
    assert stale.json() == fresh.json()
    assert stale.headers["x-rone-upstream-cache"] == "STALE"
    assert stale.headers["x-rone-fetched-at"] == fresh.headers["x-rone-fetched-at"]


def test_the_stale_label_reaches_the_header_from_a_sync_route() -> None:
    # Sync routes run in a worker thread with a copy of the context; the label must still get out.
    app = FastAPI()
    app.add_middleware(PublicCacheHeaders)

    @app.get("/api/heroes/x")
    def route() -> dict[str, str]:
        _mark_stale()
        return {"ok": "yes"}

    @app.get("/api/heroes/y")
    def plain() -> dict[str, str]:
        return {"ok": "yes"}

    client = TestClient(app)
    assert client.get("/api/heroes/x").headers["x-rone-upstream-cache"] == "STALE"
    assert "x-rone-upstream-cache" not in client.get("/api/heroes/y").headers


RATINGS_OFFLINE = {"code": 10407, "message": "接口下线", "traceID": "0", "data": None}
RATINGS_PAGE = {"code": 0, "message": "Success", "data": {"total": 0, "list": [], "has_more": False}}


@pytest.mark.parametrize("path", ["/api/academy/heroes/ratings", "/api/academy/heroes/ratings/3275335"])
def test_ratings_the_game_server_refuses_are_an_error_not_a_cached_success(monkeypatch, path: str) -> None:
    # Dec 2026: the game's server took the ratings offline and answered HTTP 200 with code 10407. That came out as
    # a 200 marked `public`, so the edge and browsers kept an error that looked like data.
    monkeypatch.setattr("app.services.academy.request_json", lambda **_: RATINGS_OFFLINE)

    response = TestClient(real_app).get(path)

    assert response.status_code == 503
    body = response.json()
    assert body["code"] == "UPSTREAM_UNAVAILABLE"
    assert body["details"] == {"upstream_code": 10407, "upstream_message": "接口下线"}
    assert response.headers["cache-control"] == "private"
    assert "etag" not in response.headers


def test_ratings_fall_back_on_the_last_good_answer_when_the_game_server_refuses(monkeypatch) -> None:
    upstream = Upstream(RATINGS_PAGE, RATINGS_OFFLINE)
    monkeypatch.setattr("app.services.academy.request_json", lambda **_: upstream())
    client = TestClient(real_app)

    fresh = client.get("/api/academy/heroes/ratings")
    monkeypatch.setattr(upstream_cache, "fresh_seconds", 0)
    stale = client.get("/api/academy/heroes/ratings")

    assert fresh.status_code == stale.status_code == 200
    assert stale.json() == fresh.json()
    assert stale.headers["x-rone-upstream-cache"] == "STALE"
