"""Player data is reused for a minute per account, and never crosses accounts or reaches a shared cache."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core import account_cache as module
from app.core.account_cache import AccountCache
from app.main import app
from app.services import user as service

client = TestClient(app)

PRIVACY = {"code": 0, "data": {"popup_shown": True, "privacy": True}, "message": "Success", "traceID": "t"}


def _upstream(monkeypatch: pytest.MonkeyPatch, answer: Any = None) -> list[tuple[str, str]]:
    """Stand in for the game's server; returns each call as (URL, token). Answers differ by token."""
    calls: list[tuple[str, str]] = []

    def send(*, url: str, headers: dict, method: str = "GET", **_: Any) -> Any:
        token = headers.get("x-token", "")
        calls.append((url, token))
        return answer if answer is not None else {**PRIVACY, "traceID": token}

    monkeypatch.setattr(service, "request_json", send)
    monkeypatch.setattr(service, "request_form", send)
    monkeypatch.setattr(service.BaseUserPathProvider, "get_base_url_path_auth", lambda: "https://auth.test")
    monkeypatch.setattr(service.BaseUserPathProvider, "get_base_url_path_stats", lambda: "https://stats.test")
    monkeypatch.setattr(service.UpstreamProvider, "get", lambda route: route)
    return calls


def _get(path: str, token: str = "token-a"):
    return client.get(path, headers={"Authorization": f"Bearer {token}"})


@pytest.mark.parametrize("path", ["/api/user/info", "/api/user/stats", "/api/user/season"])
def test_the_same_account_is_answered_from_the_cache(monkeypatch: pytest.MonkeyPatch, path: str) -> None:
    calls = _upstream(monkeypatch)

    first, second = _get(path), _get(path)

    assert first.status_code == 200
    assert first.json() == second.json()
    assert len(calls) == 1
    assert second.headers["cache-control"] == "private"


def test_one_account_never_gets_another_s_answer(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _upstream(monkeypatch)

    assert _get("/api/user/stats", "token-a").json()["traceID"] == "token-a"
    assert _get("/api/user/stats", "token-b").json()["traceID"] == "token-b"
    assert [token for _, token in calls] == ["token-a", "token-b"]


def test_different_questions_are_kept_apart(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _upstream(monkeypatch)

    for path in ("/api/user/friends?sid=40", "/api/user/friends?sid=39", "/api/user/friends?sid=40&lang=id"):
        _get(path)
    for match in ("1", "2"):
        _get(f"/api/user/matches/{match}?sid=40")

    assert len(calls) == 5


def test_the_answer_is_asked_again_after_a_minute(monkeypatch: pytest.MonkeyPatch) -> None:
    now = [1000.0]
    monkeypatch.setattr(module, "monotonic", lambda: now[0])
    calls = _upstream(monkeypatch)

    _get("/api/user/stats")
    now[0] += 59
    _get("/api/user/stats")
    assert len(calls) == 1
    now[0] += 2
    _get("/api/user/stats")
    assert len(calls) == 2


def test_an_error_answer_is_not_kept() -> None:
    cache = AccountCache()

    cache.get("token", "stats", lambda: {"code": 1001, "data": "", "msg": "expired"})

    assert len(cache) == 0


@pytest.mark.parametrize("path", ["/api/user/privacy/settings?visibility=visible", "/api/user/auth/logout"])
def test_a_change_is_always_sent_and_drops_that_account_s_answers(monkeypatch: pytest.MonkeyPatch, path: str) -> None:
    calls = _upstream(monkeypatch, {**PRIVACY, "msg": "ok"})
    _get("/api/user/privacy/settings", "token-a")
    _get("/api/user/privacy/settings", "token-b")
    headers = {"Authorization": "Bearer token-a"}

    client.post(path, headers=headers)
    client.post(path, headers=headers)
    assert len(calls) == 4

    _get("/api/user/privacy/settings", "token-a")
    assert len(calls) == 5
    _get("/api/user/privacy/settings", "token-b")
    assert len(calls) == 5


def test_sign_in_is_never_answered_from_the_cache(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _upstream(monkeypatch, {"code": 0, "data": "", "msg": "ok"})

    for _ in range(2):
        client.post("/api/user/auth/send-vc", json={"role_id": 1234567890, "zone_id": 1234})

    assert len(calls) == 2


def test_tokens_are_not_held_and_the_cache_is_bounded() -> None:
    cache = AccountCache(max_entries=2)
    for number in range(3):
        cache.get("secret-token", ("stats", number), lambda: {"code": 0})

    assert len(cache) == 2
    assert "secret-token" not in repr(cache._entries)


def test_an_answer_fetched_while_the_account_changed_is_not_kept() -> None:
    cache = AccountCache()

    def load() -> dict[str, int]:
        cache.forget("token")  # a privacy change lands while this read is in flight
        return {"code": 0}

    cache.get("token", "privacy", load)

    assert len(cache) == 0
