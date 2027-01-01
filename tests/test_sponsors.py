"""The sponsor list (`core/sponsors.py`): dates, places, and where sponsors may and may not appear."""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core import sponsors
from app.main import app

client = TestClient(app)
PUBLIC = Path(__file__).resolve().parent.parent / "public"

TODAY = sponsors.today()
DAY = timedelta(days=1)


def entry(name: str, tier: str, since: date = TODAY - DAY, until: date = TODAY + 30 * DAY, **extra: str) -> dict[str, str]:
    row = {"name": name, "url": f"https://{name.lower().replace(' ', '')}.example", "tier": tier, "since": since.isoformat(), "until": until.isoformat(), **extra}
    if next(t for t in sponsors.TIERS if t["key"] == tier)["logo"]:
        slug = name.lower().replace(" ", "-")
        row |= {"logo": f"/images/sponsors/{slug}.svg", "logo_mono": f"/images/sponsors/{slug}-mono.svg"}
    return row


def test_every_listed_sponsor_is_valid_and_has_its_logo_files() -> None:
    for sponsor in sponsors.SPONSORS:
        assert sponsors.check(sponsor) == [], sponsor.get("name")
        for key in ("logo", "logo_mono"):
            if sponsor.get(key):
                assert (PUBLIC / sponsor[key].lstrip("/")).is_file(), sponsor[key]


def test_check_names_what_is_wrong() -> None:
    assert sponsors.check(entry("Fine Co", "silver")) == []
    assert "tier must be one of" in sponsors.check({**entry("A", "backer"), "tier": "platinum"})[0]
    assert sponsors.check({**entry("A", "backer"), "url": "http://a.example"}) == ["url must start with https://"]
    assert sponsors.check({**entry("A", "bronze"), "logo": "https://elsewhere.example/a.svg"}) == ["logo must be a file under /images/sponsors/"]
    assert sponsors.check({**entry("A", "backer"), "until": "soon"}) == ["until must be YYYY-MM-DD"]


def test_only_sponsors_in_their_paid_period_are_shown() -> None:
    rows = [
        entry("Current", "backer"),
        entry("Ended", "backer", since=TODAY - 40 * DAY, until=TODAY - DAY),
        entry("Not yet", "backer", since=TODAY + DAY),
        entry("Last day", "backer", until=TODAY),
        {**entry("Broken", "backer"), "since": "2026-13-01x"},
    ]
    assert [s["name"] for s in sponsors.active(TODAY, rows)] == ["Current", "Last day"]


def test_places_are_counted_and_never_overfilled() -> None:
    rows = [entry(f"Bronze {i}", "bronze") for i in range(3)] + [entry(f"Title {i}", "title") for i in range(2)]
    wall = {tier["key"]: tier for tier in sponsors.wall(TODAY, rows)}
    assert wall["bronze"]["open"] == 7 and len(wall["bronze"]["sponsors"]) == 3
    assert wall["title"]["open"] == 0 and [s["name"] for s in wall["title"]["sponsors"]] == ["Title 0"]
    assert wall["gold"]["open"] == 3 and wall["silver"]["open"] == 5
    assert wall["backer"]["open"] is None
    # Largest tier first on the wall.
    assert [tier["key"] for tier in sponsors.wall(TODAY, [])] == ["title", "gold", "silver", "bronze", "app-partner", "backer", "supporter"]


@pytest.fixture
def nobody(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sponsors, "SPONSORS", [])


def test_an_empty_wall_shows_every_open_place(nobody: None) -> None:
    page = client.get("/buckme").text
    assert "No sponsors yet, so each place carries its tier's name" in page
    # The wall names every place; Title, Gold and Silver are named once more in the footer.
    assert page.count("<span>Title sponsor</span>") == 2
    assert all(page.count(f"<span>Gold sponsor {n}</span>") == 2 for n in range(1, 4))
    assert all(page.count(f"<span>Silver sponsor {n}</span>") == 2 for n in range(1, 6))
    assert all(page.count(f"<span>Bronze sponsor {n}</span>") == 1 for n in range(1, 11))
    assert "App partner 4" in page and "Backer 4" in page and "Supporter 6" in page
    assert "Built with Rone Arena" in page and "Where else your logo shows" not in page
    assert 'rel="sponsored' not in page


def test_open_places_are_numbered_after_the_taken_ones() -> None:
    wall = {tier["key"]: tier for tier in sponsors.wall(TODAY, [entry("Real Gold", "gold"), entry("Real Backer", "backer")])}
    assert [slot["label"] for slot in wall["gold"]["slots"]] == ["Real Gold", "Gold sponsor 2", "Gold sponsor 3"]
    assert [slot["label"] for slot in wall["title"]["slots"]] == ["Title sponsor"]
    # An unlimited tier shows samples only while it is empty.
    assert [slot["label"] for slot in wall["backer"]["slots"]] == ["Real Backer"]
    assert len(wall["supporter"]["slots"]) == 6


@pytest.fixture
def listed(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, str]]:
    rows = [
        entry("Zeta Title Example", "title"),
        entry("Quill Silver Example", "silver"),
        entry("Partner App Example", "app-partner", showcase="Arena Card"),
        entry("Backer Person Example", "backer"),
        entry("Old Gold Example", "gold", since=TODAY - 60 * DAY, until=TODAY - 2 * DAY),
    ]
    monkeypatch.setattr(sponsors, "SPONSORS", rows)
    return rows


def test_sponsors_show_on_the_support_page_and_its_twin(listed: list[dict[str, str]]) -> None:
    page = client.get("/buckme").text
    for name in ("Zeta Title Example", "Partner App Example", "Backer Person Example"):
        assert name in page
    assert 'alt="Quill Silver Example"' in page
    assert "Old Gold Example" not in page
    # Four on the wall, and Title and Silver again in the footer.
    assert page.count('rel="sponsored noopener"') == 6
    assert "No sponsors yet" not in page
    assert "Zeta Title Example (Title)" in client.get("/buckme.md").text

    data = client.get("/api/buckme").json()["data"]
    assert [s["name"] for s in data["sponsors"]] == ["Zeta Title Example", "Quill Silver Example", "Partner App Example", "Backer Person Example"]
    assert data["sponsors"][0]["logo"].startswith("https://") and data["sponsors"][0]["logo"].endswith("/images/sponsors/zeta-title-example.svg")
    assert {t["key"]: t["open"] for t in data["tiers"]}["title"] == 0


def test_a_supporter_is_a_name_on_the_support_page_only(monkeypatch: pytest.MonkeyPatch) -> None:
    row = {"name": "@supporter-example", "tier": "supporter", "since": str(TODAY), "until": str(TODAY)}
    monkeypatch.setattr(sponsors, "SPONSORS", [row])
    assert sponsors.check(row) == []
    page = client.get("/buckme").text
    assert f'<li data-until="{TODAY}">@supporter-example</li>' in page and "1 this month" in page and "Supporter 1" not in page
    assert "- @supporter-example (Supporter)" in client.get("/buckme.md").text
    assert client.get("/api/buckme").json()["data"]["sponsors"][0]["url"] is None
    for path in ("/", "/docs", "/showcase", "/llms.txt", "/llms-full.txt"):
        assert "@supporter-example" not in client.get(path).text, path
    assert sponsors.active(TODAY + DAY, [row]) == []


def test_sponsors_never_reach_llms_files_other_twins_or_api_answers(listed: list[dict[str, str]]) -> None:
    names = [row["name"] for row in listed]
    for path in ("/llms.txt", "/llms-full.txt", "/index.md", "/showcase.md", "/docs.md", "/docs/heroes.md", "/api", "/api/openapi.json"):
        response = client.get(path)
        text = response.text + "".join(f"{k}: {v}" for k, v in response.headers.items())
        assert not any(name in text for name in names), path
    # Neither do the names of the open places.
    for path in ("/llms.txt", "/llms-full.txt", "/index.md", "/docs.md", "/showcase.md", "/buckme.md", "/api/buckme"):
        text = client.get(path).text
        assert not any(label in text for label in ("Title sponsor", "Gold sponsor 1", "Silver sponsor 1", "App partner 1")), path
    # The buckme answer is the one place, and its headers carry nothing either.
    headers = client.get("/api/buckme").headers
    assert not any(name in value for value in headers.values() for name in names)


def test_an_app_partner_gets_the_showcase_badge(listed: list[dict[str, str]]) -> None:
    page = client.get("/showcase").text
    card = page[page.index('id="project-arena-card"'):]
    card = card[: card.index("</section>")]
    assert "Built with Rone Arena" in card
    other = page[page.index('id="project-arena-academy"'):]
    assert "Built with Rone Arena" not in other[: other.index("</section>")]


def test_an_empty_showcase_shows_the_app_partner_place(nobody: None) -> None:
    page = client.get("/showcase").text
    section = page[page.index('id="app-partner-1"'):]
    assert "Built with Rone Arena" in section[: section.index("</section>")]


def test_a_real_app_partner_replaces_the_sample(listed: list[dict[str, str]]) -> None:
    assert 'id="app-partner-1"' not in client.get("/showcase").text


def test_every_place_is_named_until_it_is_taken(nobody: None) -> None:
    # How often each page names Title, Gold and Silver: under the heading, in its own block, in the footer.
    for path, title, gold, silver in (("/", 3, 2, 1), ("/docs", 3, 2, 2), ("/docs/heroes", 1, 1, 1), ("/esports/id", 1, 1, 1), ("/showcase", 1, 1, 1)):
        page = client.get(path).text
        assert page.count("<span>Title sponsor</span>") == title, path
        assert all(page.count(f"<span>Gold sponsor {n}</span>") == gold for n in range(1, 4)), path
        assert all(page.count(f"<span>Silver sponsor {n}</span>") == silver for n in range(1, 6)), path
        assert "Bronze sponsor" not in page and 'rel="sponsored' not in page, path


def test_a_sponsor_takes_the_place_of_its_tier(listed: list[dict[str, str]], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sponsors, "SPONSORS", [*listed, entry("Gold Row Example", "gold")])
    page = client.get("/").text
    assert page.count('alt="Zeta Title Example"') == 3 and "<span>Title sponsor</span>" not in page
    assert page.count('alt="Gold Row Example"') == 2 and "gold-row-example-mono.svg" in page
    assert "<span>Gold sponsor 1</span>" not in page and page.count("<span>Gold sponsor 2</span>") == 2
    # Silver shows in the footer only; name tiers and past sponsors nowhere outside /buckme.
    assert page.count('alt="Quill Silver Example"') == 1
    assert page.count('rel="sponsored noopener"') == 6
    for name in ("Partner App Example", "Backer Person Example", "Old Gold Example"):
        assert name not in page
    assert "Zeta Title Example" not in client.get("/index.md").text
