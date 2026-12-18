from __future__ import annotations

import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import feeds

client = TestClient(app)
ATOM = "{http://www.w3.org/2005/Atom}"

ITEMS = [
    {
        "title": "2.2.38 Patch Notes & <more>",
        "link": "https://academy.test/news/1",
        "id": "https://api.test/api/news/1",
        "date": datetime(2026, 12, 16, 8, tzinfo=UTC),
        "image": "https://images.test/cover.jpg",
        "summary": "Patch 2.2.38",
    },
    {"title": "A story", "link": "https://academy.test/lore/2", "id": "https://api.test/api/lore/2", "date": None, "image": None, "summary": None},
]


def test_rss_is_well_formed_and_escapes_text() -> None:
    body = feeds.render_rss("news", ITEMS, self_url="https://api.test/api/feeds/news.rss", link="https://academy.test/news", lang="en")
    channel = ET.fromstring(body).find("channel")

    assert channel is not None
    items = channel.findall("item")
    assert items[0].findtext("title") == "2.2.38 Patch Notes & <more>"
    assert items[0].findtext("guid") == "https://api.test/api/news/1"
    assert items[0].findtext("pubDate") == "Wed, 16 Dec 2026 08:00:00 +0000"
    assert items[0].find("enclosure").get("type") == "image/jpeg"
    assert items[1].find("pubDate") is None and items[1].find("enclosure") is None
    assert channel.findtext("lastBuildDate") == "Wed, 16 Dec 2026 08:00:00 +0000"


def test_atom_gives_every_entry_a_date_that_does_not_change_per_request() -> None:
    first = feeds.render_atom("lore", ITEMS[1:], self_url="https://api.test/api/feeds/lore.atom", link="https://academy.test/lore", lang="en")
    second = feeds.render_atom("lore", ITEMS[1:], self_url="https://api.test/api/feeds/lore.atom", link="https://academy.test/lore", lang="en")

    assert first == second
    entry = ET.fromstring(first).find(f"{ATOM}entry")
    assert entry is not None and entry.findtext(f"{ATOM}updated").endswith("T00:00:00+00:00")


@pytest.fixture
def items(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    calls: list[dict[str, Any]] = []

    def fake(feed: str, **kwargs: Any) -> list[dict[str, Any]]:
        calls.append({"feed": feed, **kwargs})
        return ITEMS

    monkeypatch.setattr(feeds, "feed_items", fake)
    return calls


def test_feed_routes_answer_xml_with_shared_caching(items: list[dict[str, Any]]) -> None:
    rss = client.get("/api/feeds/videos.rss", params={"channel": "skins", "hero": "fanny", "size": 5})
    atom = client.get("/api/feeds/patches.atom")

    assert rss.status_code == 200 and rss.headers["content-type"].startswith("application/rss+xml")
    assert atom.status_code == 200 and atom.headers["content-type"].startswith("application/atom+xml")
    assert rss.headers["cache-control"].startswith("public") and "etag" in rss.headers
    ET.fromstring(rss.content)
    ET.fromstring(atom.content)
    assert items[0] == {"feed": "videos", "channel": "skins", "hero": "fanny", "lang": "en", "size": 5}


def test_feed_routes_refuse_unknown_feeds_channels_and_misplaced_heroes(items: list[dict[str, Any]]) -> None:
    assert client.get("/api/feeds/nope.rss").status_code == 422
    assert client.get("/api/feeds/news.rss", params={"channel": "skins"}).status_code == 422
    assert client.get("/api/feeds/lore.atom", params={"channel": "patch"}).status_code == 422
    assert client.get("/api/feeds/news.rss", params={"hero": "fanny"}).status_code == 422
    assert client.get("/api/feeds/news.rss", params={"size": 51}).status_code == 422
    assert items == []


def test_patch_items_link_the_academy_patch_page(monkeypatch: pytest.MonkeyPatch) -> None:
    listing = [{"version": "2.2.38", "title": "2.2.38 PATCH NOTES", "post_id": 900, "date": 1797408000000, "cover": None, "detail": "/api/patches/2.2.38"}]
    monkeypatch.setattr("app.services.patches.list_patches", lambda lang="en": listing)
    (item,) = feeds.feed_items("patches", channel=None, hero=None, lang="en", size=5)
    assert item["link"].endswith("/news/patches/2.2.38") and item["id"].endswith("/api/patches/2.2.38")
