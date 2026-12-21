from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.enums import SearchTypeEnum
from app.main import app
from app.services import search

client = TestClient(app)


def _row(kind: str, item_id: int, name: str) -> dict[str, Any]:
    return {"type": kind, "id": item_id, "name": name, "image": None, "detail": f"/api/{kind}/{item_id}"}


@pytest.fixture
def lists(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, str, int]]:
    post_calls: list[tuple[str, str, int]] = []
    heroes = [_row("hero", 17, "Fanny"), _row("hero", 1, "Miya"), _row("hero", 90, "Yi Sun-shin"), _row("hero", 5, "Fan Club")]
    items = [_row("item", 3, "Blade Armor"), _row("item", 4, "Azure Blade"), _row("item", 5, "Blade of Despair")]
    monkeypatch.setattr(search, "_LISTS", {
        SearchTypeEnum.HEROES: lambda lang: heroes,
        SearchTypeEnum.ITEMS: lambda lang: items,
        SearchTypeEnum.SPELLS: lambda lang: [],
        SearchTypeEnum.EMBLEMS: lambda lang: [],
    })

    def posts(kind: str):
        def run(query: str, lang: str, limit: int) -> list[dict[str, Any]]:
            post_calls.append((kind, query, limit))
            return [_row(kind, 9, f"{query} post")]
        return run

    monkeypatch.setattr(search, "_POSTS", {SearchTypeEnum.NEWS: posts("news"), SearchTypeEnum.VIDEOS: posts("video")})
    return post_calls


def test_names_rank_exact_then_prefix_then_contains(lists: list[Any]) -> None:
    data = search.search("blade", types=[SearchTypeEnum.ITEMS], lang="en", limit=5)["data"]
    assert [row["name"] for row in data["results"]["items"]] == ["Blade Armor", "Blade of Despair", "Azure Blade"]

    heroes = search.search("yi sun shin", types=[SearchTypeEnum.HEROES], lang="en", limit=5)["data"]["results"]["heroes"]
    assert [row["id"] for row in heroes] == [90]

    fan = search.search("Fan", types=[SearchTypeEnum.HEROES], lang="en", limit=1)["data"]["results"]["heroes"]
    assert [row["name"] for row in fan] == ["Fan Club"]


def test_the_route_searches_every_type_unless_told(lists: list[Any]) -> None:
    every = client.get("/api/search", params={"q": "fan"})
    assert every.status_code == 200
    data = every.json()["data"]
    assert list(data["results"]) == [member.value for member in SearchTypeEnum]
    assert data["total"] == sum(len(rows) for rows in data["results"].values())
    assert lists == [("news", "fan", 5), ("video", "fan", 5)]

    only = client.get("/api/search", params=[("q", "fan"), ("types", "heroes"), ("types", "videos"), ("limit", "2")]).json()["data"]
    assert list(only["results"]) == ["heroes", "videos"]


def test_the_route_checks_its_input(lists: list[Any]) -> None:
    assert client.get("/api/search", params={"q": "f"}).status_code == 422
    assert client.get("/api/search", params={"q": "fan", "types": "skins"}).status_code == 422
    assert client.get("/api/search", params={"q": "fan", "limit": 21}).status_code == 422
    assert lists == []


def test_an_emblem_is_found_by_its_talent_id(monkeypatch: pytest.MonkeyPatch) -> None:
    # The talent pages and /api/academy/emblems key a talent by `giftid`; the skill id is kept beside it.
    record = {"data": {"giftid": 631, "emblemskill": {"skillid": 62040, "skillname": "Lethal Ignition", "skillicon": None}}}
    monkeypatch.setattr("app.services.academy.fetch_academy_post", lambda *args, **kwargs: {"code": 0, "data": {"records": [record]}})

    (row,) = search._emblems("en")
    assert (row["id"], row["skill_id"], row["name"]) == (631, 62040, "Lethal Ignition")
