from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import patches
from app.services.heroes import HeroIndex

client = TestClient(app)

HERO_IDS = {"masha": 47, "dori": 134, "aurora": 23, "zilong": 16, "ixia": 110, "fanny": 17, "chip": 125, "helcurt": 38}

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
    assert sections == [{"title": None, "group": None, "kind": "other", "scope": "all", "notes": ["Thanks for playing!", "See you next season."], "entries": []}]


LAYOUT = """
<h2>2. Hero Adjustments</h2>
<p>[Masha] (↓)</p>
<p>[Ultimate] (↓)</p>
<p>Cooldown: 40s &gt;&gt; 45s</p>
<p></p>
<p>[Classic Zilong] (↓)</p>
<p>Too strong in Classic.</p>
<p>[Passive] (↓)</p>
<p>Damage: 100 &gt;&gt; 90</p>
<p></p>
<p>Fanny (↑)</p>
<p>[Attributes] (↑)</p>
<p>Energy Regen: 4 &gt;&gt; 5</p>
<h2>3. Battlefield Adjustments</h2>
<p></p>
<p>Mythical Honor Battlefield</p>
<p>[Ixia] (↑)</p>
<p>Damage: 10 &gt;&gt; 12</p>
<p></p>
<p>Control Optimization</p>
<p>1. Smoother joystick.</p>
<h2>4. Mode Adjustments</h2>
<p></p>
<p>Brawl</p>
<p>Masha (↑) Added: DMG +10%</p>
<p>[Masha] (↑)</p>
<p>Damage Dealt -4%, Damage Taken: +2% &gt;&gt; +4%</p>
"""


def test_sub_headings_scopes_and_hero_versions() -> None:
    sections = patches.parse_patch(LAYOUT, HERO_IDS)["sections"]
    shape = [(s["title"], s["group"], s["kind"], s["scope"]) for s in sections]
    assert shape == [
        ("Hero Adjustments", "Hero Adjustments", "hero", "all"),
        ("Mythical Honor Battlefield", "Battlefield Adjustments", "battlefield", "mythical-honor"),
        ("Control Optimization", "Battlefield Adjustments", "battlefield", "all"),
        ("Brawl", "Mode Adjustments", "mode", "mode"),
    ]
    masha, zilong, fanny = sections[0]["entries"]
    # A marked hero version after a hero's parts is its own entry, never a part of the previous hero.
    assert [part["name"] for part in masha["parts"]] == ["Ultimate"]
    assert (zilong["name"], zilong["hero_id"], zilong["variant"], zilong["change"]) == ("Classic Zilong", 16, "Classic", "nerf")
    assert [part["name"] for part in zilong["parts"]] == ["Passive"]
    # Some posts drop the brackets around a hero name.
    assert (fanny["name"], fanny["hero_id"], fanny["change"]) == ("Fanny", 17, "buff")
    assert fanny["parts"][0]["changes"][0]["after"] == "5"

    assert sections[1]["entries"][0]["hero_id"] == 110
    assert sections[2]["notes"] == ["1. Smoother joystick."] and sections[2]["entries"] == []
    # Mode balance lines are kept whole: they do not split into one before and after.
    brawl = sections[3]["entries"][0]
    assert brawl["changes"] == [{"text": "Damage Dealt -4%, Damage Taken: +2% >> +4%", "stat": None, "before": None, "after": None}]


# Older posts (1.8.56, 1.8.78): every line sits after an empty block, heroes and parts carry no brackets, a hero ends
# with an unmarked "Others" part, and a revamped hero's skills are plain lines.
OLD_LAYOUT = "<div></div>".join(f"<div>{line}</div>" for line in (
    "Revamped Heroes: Shadowbringer - Helcurt",
    "Hero Feature: A hunter that strikes from the shadows.",
    "Passive - Shadow of Styx",
    "Gains a stack when hidden.",
    "Skill 1 - Hidden Terror",
    "Hero Adjustments",
    "Chip (&uarr;)",
    "Attributes (&uarr;)",
    "Physical Defense Growth: 4.2 &gt;&gt; 7.2",
    "Special Skill (&uarr;)",
    "Cooldown: 40s &gt;&gt; 20s",
    "Others Removed Chip's Camera Overlay Feature",
    "The overlay may cause lag, so it is removed for now.",
    "Fanny (&uarr;)",
    "Reduced the Energy Cost of some skills.",
    "Skill 1 - Steel Cable (&uarr;)",
    "Ultimate (&darr;)",
    "Remove Effect: Remove debuffs",
    "Energy Cost: 20 &gt;&gt; 15",
    "Others",
    "Adjusted her hitbox.",
))


def test_the_older_layout_keeps_parts_with_their_hero() -> None:
    sections = patches.parse_patch(f"<h2>Hero Adjustments</h2>{OLD_LAYOUT}", HERO_IDS)["sections"]
    # The plain "Hero Adjustments" line opens a sub-section; nothing else does ("Others" stays a part).
    assert [(s["title"], s["group"]) for s in sections] == [("Hero Adjustments", "Hero Adjustments")] * 2
    (helcurt,), (chip, fanny) = sections[0]["entries"], sections[1]["entries"]
    assert (helcurt["hero_id"], helcurt["change"]) == (38, "revamp")
    assert [p["name"] for p in helcurt["parts"]] == ["Passive - Shadow of Styx", "Skill 1 - Hidden Terror"]
    assert helcurt["parts"][0]["notes"] == ["Gains a stack when hidden."]
    assert [(p["name"], p["change"]) for p in chip["parts"]] == [("Attributes", "buff"), ("Special Skill", "buff"), ("Others", None)]
    assert chip["parts"][1]["changes"][0]["after"] == "20s"
    assert chip["parts"][2]["notes"] == ["Removed Chip's Camera Overlay Feature", "The overlay may cause lag, so it is removed for now."]
    assert [(p["name"], p["change"]) for p in fanny["parts"]] == [("Skill 1 - Steel Cable", "buff"), ("Ultimate", "nerf"), ("Others", None)]
    ultimate = fanny["parts"][1]
    assert ultimate["notes"] == ["Remove Effect: Remove debuffs"] and ultimate["changes"][0]["stat"] == "Energy Cost"


def test_an_unknown_marked_name_outside_a_hero_is_not_a_part() -> None:
    # "Skill 2 (↑)" is only a part while a hero is open; "Others" is only a part of a hero.
    sections = patches.parse_patch("<h2>System Adjustments</h2><div>Skill 2 (&uarr;)</div><div></div><div>Others</div><div></div><div>Updated the Jungle icon.</div>", HERO_IDS)["sections"]
    assert all(entry["name"] != "Others" for section in sections for entry in section["entries"])
    assert sections[-1]["title"] == "Others" and sections[-1]["notes"] == ["Updated the Jungle icon."]


def test_each_hero_is_listed_once_preferring_the_regular_game() -> None:
    sections = patches.parse_patch(LAYOUT, HERO_IDS)["sections"]
    heroes = {hero["hero_id"]: hero for hero in patches._heroes(sections)}
    assert heroes[47]["scope"] == "all" and heroes[47]["section"] == "Hero Adjustments"
    assert heroes[110]["scope"] == "mythical-honor"
    assert heroes[16]["variant"] == "Classic"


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

    patches._parsed.cache_clear()
    monkeypatch.setattr(patches, "list_patches", lambda lang=patches.SOURCE_LANG: listing)
    monkeypatch.setattr(patches, "fetch_news_detail", detail)
    monkeypatch.setattr(patches, "get_hero_index", lambda lang: HeroIndex(max_id=134, ids_by_name=HERO_IDS))
    monkeypatch.setattr("app.api.routers.patches.require_hero_id", lambda identifier, lang: HERO_IDS[identifier])
    monkeypatch.setattr("app.api.routers.heroes.require_hero_id", lambda identifier, lang: HERO_IDS[str(identifier).lower()])
    yield calls
    patches._parsed.cache_clear()


def test_latest_is_the_newest_patch_and_lists_its_heroes(source: list[Any]) -> None:
    response = client.get("/api/patches/latest")

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["version"] == "2.2.38" and data["has_text"] is True and "brief" not in data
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


def test_patches_are_always_read_in_english(source: list[Any]) -> None:
    english = client.get("/api/patches/2.2.38").json()["data"]
    assert client.get("/api/patches/2.2.38", params={"lang": "id"}).json()["data"] == english
    assert source == [900]


def test_a_heros_history_gathers_every_patch_in_one_request(source: list[Any]) -> None:
    response = client.get("/api/heroes/masha/patches")

    assert response.status_code == 200 and response.headers["cache-control"].startswith("public")
    data = response.json()["data"]
    assert data["hero_id"] == 47 and data["total"] == 1 and data["patches_checked"] == 2
    assert data["newest_checked"]["version"] == "2.2.38" and data["oldest_checked"]["version"] == "2.2.16"
    assert data["without_text"] == ["2.2.16"]
    record = data["records"][0]
    assert (record["version"], record["section"], record["kind"], record["scope"], record["change"]) == ("2.2.38", "Hero Adjustments", "hero", "all", "nerf")
    assert [part["name"] for part in record["parts"]] == ["Skill 1", "Passive"]
    # Patches are read one after another, each once.
    assert source == [900, 800]
    client.get("/api/heroes/masha/patches")
    assert source == [900, 800]


def test_a_hero_in_no_patch_has_an_empty_history(source: list[Any]) -> None:
    data = client.get("/api/heroes/zilong/patches").json()["data"]
    assert data["total"] == 0 and data["records"] == [] and data["patches_checked"] == 2
