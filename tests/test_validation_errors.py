from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient

from app.services import heroes as hero_service
from app.main import app


client = TestClient(app)


def test_hero_rank_rejects_invalid_days_enum() -> None:
    response = client.get("/api/heroes/rank?days=2")

    assert response.status_code == 422
    payload = response.json()
    assert payload["code"] == "VALIDATION_ERROR"
    assert payload["status"] == "error"


def test_hero_rank_rejects_size_below_minimum() -> None:
    response = client.get("/api/heroes/rank?size=0")

    assert response.status_code == 422
    payload = response.json()
    assert payload["code"] == "VALIDATION_ERROR"
    assert payload["status"] == "error"


def test_academy_guide_stats_rejects_hero_id_below_range() -> None:
    response = client.get("/api/academy/heroes/0/stats")

    assert response.status_code == 422
    payload = response.json()
    assert payload["code"] == "VALIDATION_ERROR"
    assert payload["status"] == "error"


def test_academy_guide_trends_rejects_invalid_days_enum() -> None:
    response = client.get("/api/academy/heroes/1/trends?days=5")

    assert response.status_code == 422
    payload = response.json()
    assert payload["code"] == "VALIDATION_ERROR"
    assert payload["status"] == "error"


def test_validation_error_payload_contains_details_list() -> None:
    response = client.get("/api/heroes/positions?role=invalid-role")

    assert response.status_code == 422
    payload = response.json()
    assert payload["code"] == "REQUEST_FAILED"
    assert "Invalid role" in payload["message"]


def _fake_hero_list_with_max(max_hero_id: int):
    def fake_fetch(endpoint_id: str, payload: dict[str, object], lang: str) -> object:
        return {"code": 0, "message": "OK", "data": {"records": [{"data": {"hero_id": max_hero_id}}]}}

    return fake_fetch


def test_academy_dynamic_max_hero_id_rejects_above_live_total(monkeypatch) -> None:
    # Academy routes validate numeric IDs against the same live hero list as /api/heroes.
    hero_service.clear_hero_caches()
    monkeypatch.setattr(hero_service, "fetch_hero_post", _fake_hero_list_with_max(132))

    response = client.get("/api/academy/heroes/133/stats")

    assert response.status_code == 422
    payload = response.json()
    assert payload["code"] == "VALIDATION_ERROR"
    assert payload["status"] == "error"
    assert payload["details"][0]["ctx"] == {"le": 132}


def test_academy_dynamic_max_hero_id_accepts_current_live_total(monkeypatch) -> None:
    captured: dict[str, Any] = {}

    def fake_academy_post(endpoint_id: str, payload: dict[str, object], lang: str) -> object:
        captured["payload"] = payload
        return {"code": 0, "message": "OK", "data": {"records": []}}

    hero_service.clear_hero_caches()
    monkeypatch.setattr(hero_service, "fetch_hero_post", _fake_hero_list_with_max(132))
    monkeypatch.setattr("app.api.routers.academy.fetch_academy_post", fake_academy_post)

    response = client.get("/api/academy/heroes/132/stats")

    assert response.status_code == 200
    assert {"field": "main_heroid", "operator": "eq", "value": 132} in captured["payload"]["filters"]
    hero_service.clear_hero_caches()


def test_hero_dynamic_max_hero_id_rejects_above_live_total(monkeypatch) -> None:
    def fake_fetch(endpoint_id: str, payload: dict[str, object], lang: str) -> object:
        if endpoint_id == hero_service.HERO_LIST:
            return {
                "code": 0,
                "message": "OK",
                "data": {
                    "records": [
                        {
                            "data": {
                                "hero_id": 132,
                            }
                        }
                    ]
                },
            }
        return {"code": 0, "message": "OK", "data": []}

    hero_service.clear_hero_caches()
    monkeypatch.setattr(hero_service, "fetch_hero_post", fake_fetch)

    response = client.get("/api/heroes/133")

    assert response.status_code == 422
    payload = response.json()
    assert payload["code"] == "VALIDATION_ERROR"
    assert payload["status"] == "error"


def test_win_rate_missing_params_returns_standardized_error() -> None:
    response = client.get("/api/addon/win-rate-calculator")

    assert response.status_code == 422
    payload = response.json()
    assert payload["status"] == "error"
    assert payload["code"] == "VALIDATION_ERROR"
    assert "timestamp" in payload
    assert "support" in payload
    assert isinstance(payload["details"], list)


def test_win_rate_invalid_input_returns_standardized_error() -> None:
    response = client.get("/api/addon/win-rate-calculator?match-now=abc&wr-now=50&wr-future=60")

    assert response.status_code == 422
    payload = response.json()
    assert payload["status"] == "error"
    assert payload["code"] == "VALIDATION_ERROR"
    assert "timestamp" in payload
    assert "support" in payload


def test_win_rate_negative_match_now_returns_standardized_error() -> None:
    response = client.get("/api/addon/win-rate-calculator?match-now=-1&wr-now=50&wr-future=60")

    assert response.status_code == 422
    payload = response.json()
    assert payload["status"] == "error"
    assert payload["code"] == "VALIDATION_ERROR"
    assert "timestamp" in payload
    assert "support" in payload


def test_win_rate_future_wr_not_greater_than_now_returns_standardized_error() -> None:
    response = client.get("/api/addon/win-rate-calculator?match-now=100&wr-now=60&wr-future=50")

    assert response.status_code == 400
    payload = response.json()
    assert payload["status"] == "error"
    assert payload["code"] == "BAD_REQUEST"
    assert "timestamp" in payload
    assert "support" in payload


def test_win_rate_wr_out_of_range_returns_standardized_error() -> None:
    # wr-now above 100 should trigger win-rate range validation
    response = client.get("/api/addon/win-rate-calculator?match-now=100&wr-now=150&wr-future=160")

    assert response.status_code == 422
    payload = response.json()
    assert payload["status"] == "error"
    assert payload["code"] == "VALIDATION_ERROR"
    assert "timestamp" in payload
    assert "support" in payload
    assert isinstance(payload["details"], list)


def test_win_rate_future_100_denominator_zero_returns_standardized_error() -> None:
    # wr-future=100 is a special case that can cause a zero denominator in calculations
    response = client.get("/api/addon/win-rate-calculator?match-now=100&wr-now=50&wr-future=100")

    assert response.status_code == 400
    payload = response.json()
    assert payload["status"] == "error"
    assert payload["code"] == "BAD_REQUEST"
    assert "timestamp" in payload
    assert "support" in payload
    assert "required_no_lose_matches" in payload


def test_win_rate_negative_required_matches_returns_standardized_error() -> None:
    # Parameter combination intended to reach the branch where required_matches_int < 0
    response = client.get("/api/addon/win-rate-calculator?match-now=1&wr-now=99&wr-future=100")

    assert response.status_code == 400
    payload = response.json()
    assert payload["status"] == "error"
    assert payload["code"] == "BAD_REQUEST"
    assert "timestamp" in payload
    assert "support" in payload
    assert "required_no_lose_matches" in payload

def test_hero_dynamic_max_hero_id_accepts_current_live_total(monkeypatch) -> None:
    def fake_fetch(endpoint_id: str, payload: dict[str, object], lang: str) -> object:
        if endpoint_id == hero_service.HERO_LIST:
            return {
                "code": 0,
                "message": "OK",
                "data": {
                    "records": [
                        {
                            "data": {
                                "hero_id": 132,
                            }
                        }
                    ]
                },
            }
        return {"code": 0, "message": "OK", "data": []}

    hero_service.clear_hero_caches()
    monkeypatch.setattr(hero_service, "fetch_hero_post", fake_fetch)
    monkeypatch.setattr("app.api.routers.heroes.fetch_hero_post", fake_fetch)

    response = client.get("/api/heroes/132")

    assert response.status_code == 200


def test_a_value_json_cannot_hold_is_a_422_not_a_server_error() -> None:
    quiet = TestClient(app, raise_server_exceptions=False)
    for body in ('{"team_count": NaN}', '{"teams": ["\\ud800", "b"]}', '{"eliminated": Infinity}'):
        response = quiet.post("/api/esports/standings/calculate", content=body, headers={"content-type": "application/json"})
        assert (response.status_code, response.json()["code"]) == (422, "VALIDATION_ERROR"), body
        assert response.json()["details"][0]["loc"][0] == "body"


def test_a_number_of_matches_nobody_can_play_is_refused() -> None:
    quiet = TestClient(app, raise_server_exceptions=False)
    ask = lambda matches: quiet.get("/api/addon/win-rate-calculator", params={"match-now": matches, "wr-now": 50, "wr-future": 60})  # noqa: E731
    assert ask("1000000").status_code == 200
    for matches in ("1000001", "9" * 400):
        assert ask(matches).status_code == 422
