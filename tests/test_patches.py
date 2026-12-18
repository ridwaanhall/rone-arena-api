from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import patches
from app.services.heroes import HeroIndex

client = TestClient(app)

HERO_IDS = {"masha": 47, "dori": 134, "aurora": 23}

BODY = """
<p>Patch notes for the next update.</p>
<h2>Hero Adjustments</h2>
<p>[Masha] (&darr;)</p>
<p>Lower early-game pressure.</p>
<p>[Skill 1] (↓)</p>
<p>Cooldown: 8s &gt;&gt; 10s</p>
<p>[Passive] (~)</p>
<p>Now also triggers on towers.</p>
<h2>New Hero</h2>
<p>New Hero: Dori - Shepherd of Smiles</p>
<p>[Skill 2]</p>
<p>Heals nearby allies.</p>
<h2>Revamp</h2>
<p>[Revamped Heroes: Maiden of the Glacier - Aurora]</p>
<h2>Equipment Adjustments</h2>
<p>[Blade Armor] (↑)</p>
<p>Price: 1800 &gt;&gt; 1750</p>
"""


def test_versions_are_read_from_titles_only_when_whole() -> None:
    assert patches.patch_version("2.2.38 PATCH NOTES") == "2.2.38"
    assert patches.patch_version("Patch Notes 1.9.06 (Advanced Server)") == "1.9.06"
    assert patches.patch_version("Version 2.2.38.1 hotfix") is None
    assert patches.patch_version("Season 30 begins") is None
    assert patches.patch_version(None) is None


def test_the_parser_reads_heroes_parts_and_before_after_lines() -> None:
    sections = patches.parse_patch(BODY, HERO_IDS)["sections"]

    assert [section["title"] for section in sections] == [None, "Hero Adjustments", "New Hero", "Revamp", "Equipment Adjustments"]
    assert sections[0]["notes"] == ["Patch notes for the next update."]

    masha = sections[1]["entries"][0]
    assert (masha["name"], masha["change"], masha["hero_id"]) == ("Masha", "nerf", 47)
    assert masha["notes"] == ["Lower early-game pressure."]
    skill, passive = masha["parts"]
    assert (skill["name"], skill["change"]) == ("Skill 1", "nerf")
    assert skill["changes"] == [{"text": "Cooldown: 8s >> 10s", "stat": "Cooldown", "before": "8s", "after": "10s"}]
    assert (passive["change"], passive["notes"]) == ("adjust", ["Now also triggers on towers."])

    dori = sections[2]["entries"][0]
    assert (dori["name"], dori["change"], dori["hero_id"]) == ("Dori", "new", 134)
    assert dori["parts"][0]["name"] == "Skill 2" and dori["parts"][0]["change"] is None

    aurora = sections[3]["entries"][0]
    assert (aurora["name"], aurora["change"], aurora["hero_id"]) == ("Aurora", "revamp", 23)

    armor = sections[4]["entries"][0]
    assert (armor["name"], armor["change"], armor["hero_id"]) == ("Blade Armor", "buff", None)
    assert armor["changes"][0]["before"] == "1800" and armor["changes"][0]["after"] == "1750"


def test_a_post_in_another_layout_is_kept_as_notes() -> None:
    sections = patches.parse_patch("<p>Thanks for playing!</p><p>See you next season.</p>", HERO_IDS)["sections"]
    assert sections == [{"title": None, "notes": ["Thanks for playing!", "See you next season."], "entries": []}]


@pytest.fixture
def source(monkeypatch: pytest.MonkeyPatch) -> list[Any]:
    calls: list[Any] = []
    listing = [
        {"version": "2.2.38", "title": "2.2.38 PATCH NOTES", "post_id": 900, "date": 1, "cover": None, "detail": "/api/patches/2.2.38", "post": "/api/news/900"},
        {"version": "2.2.16", "title": "2.2.16 PATCH NOTES", "post_id": 800, "date": 0, "cover": None, "detail": "/api/patches/2.2.16", "post": "/api/news/800"},
    ]

    def detail(post_id: int, lang: str) -> dict[str, Any]:
        calls.append(post_id)
        return {"code": 0, "data": {"records": [{"data": {"body": BODY if post_id == 900 else "", "brief": "Short"}}]}}

    patches._patch.cache_clear()
    monkeypatch.setattr(patches, "list_patches", lambda lang: listing)
    monkeypatch.setattr(patches, "fetch_news_detail", detail)
    monkeypatch.setattr(patches, "get_hero_index", lambda lang: HeroIndex(max_id=134, ids_by_name=HERO_IDS))
    monkeypatch.setattr("app.api.routers.patches.require_hero_id", lambda identifier, lang: HERO_IDS[identifier])
    yield calls
    patches._patch.cache_clear()


def test_latest_is_the_newest_patch_and_lists_its_heroes(source: list[Any]) -> None:
    response = client.get("/api/patches/latest")

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["version"] == "2.2.38" and data["has_text"] is True and data["brief"] == "Short"
    assert [(hero["name"], hero["change"]) for hero in data["heroes"]] == [("Masha", "nerf"), ("Dori", "new"), ("Aurora", "revamp")]
    assert source == [900]
    assert response.headers["cache-control"].startswith("public")


def test_the_hero_filter_keeps_only_that_hero(source: list[Any]) -> None:
    data = client.get("/api/patches/2.2.38", params={"hero": "masha"}).json()["data"]

    assert [hero["hero_id"] for hero in data["heroes"]] == [47]
    assert [section["title"] for section in data["sections"]] == ["Hero Adjustments"]
    assert all(section["notes"] == [] for section in data["sections"])


def test_a_patch_without_text_still_answers(source: list[Any]) -> None:
    data = client.get("/api/patches/2.2.16").json()["data"]
    assert data["has_text"] is False and data["sections"] == [] and data["heroes"] == []


def test_unknown_and_malformed_versions(source: list[Any]) -> None:
    missing = client.get("/api/patches/9.9.9")
    assert missing.status_code == 404 and missing.json()["code"] == "PATCH_NOT_FOUND"
    assert client.get("/api/patches/abc").status_code == 422
