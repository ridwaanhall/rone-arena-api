"""RSS 2.0 and Atom feeds of the news, videos, fan art, lore and patch notes this API already serves.

A feed is the first page of the matching endpoint, newest first, turned into XML with the standard library only.
Each item links to the page that shows it on Arena Academy, the community site built on this API (the official pages
need a channel id we keep out of answers), and carries the API address of its data as its id.
"""
from __future__ import annotations

from datetime import UTC, datetime
from email.utils import format_datetime
from typing import Any
from xml.sax.saxutils import escape, quoteattr

from app.core import config
from app.core.enums import (
    FanArtChannelEnum,
    FanArtSortEnum,
    LoreFeedEnum,
    LoreLanguageEnum,
    NewsChannelEnum,
    NewsSortEnum,
    VideoChannelEnum,
)

ACADEMY_URL = "https://arena-academy.rone.dev"
FEED_TITLES = {
    "news": "Game news",
    "videos": "Official videos",
    "fan-art": "Fan art",
    "lore": "Lore: newest stories",
    "patches": "Patch notes",
}
FEED_DESCRIPTIONS = {
    "news": "Posts from the game's official news page, newest first.",
    "videos": "Trailers, hero spotlights, patch previews and skin showcases from the game's official site.",
    "fan-art": "Fan art shared on the game's official site. The art belongs to its makers.",
    "lore": "The newest stories, comics and pages of the game's lore site.",
    "patches": "Every game patch with its notes, newest first.",
}
_ACADEMY_PAGES = {"news": "/news", "videos": "/news/videos", "fan-art": "/news/fan-art", "patches": "/news/patches"}


def _records(answer: Any) -> list[dict[str, Any]]:
    data = answer.get("data") if isinstance(answer, dict) else None
    records = data.get("records") if isinstance(data, dict) else None
    return [record for record in records if isinstance(record, dict)] if isinstance(records, list) else []


def _date(value: Any) -> datetime | None:
    """The source's dates are milliseconds since 1970."""
    if isinstance(value, str) and value.isdigit():
        value = int(value)
    if isinstance(value, (int, float)) and value > 0:
        return datetime.fromtimestamp(value / 1000, tz=UTC)
    return None


def _api_url(path: str) -> str:
    return f"{config.BASE_URL.rstrip('/')}{path}"


def _post_item(record: dict[str, Any], *, api_path: str, page_path: str) -> dict[str, Any]:
    data = record.get("data") if isinstance(record.get("data"), dict) else {}
    post_id = record.get("id")
    title = data.get("title")
    return {
        "title": title.strip() if isinstance(title, str) else str(post_id),
        "link": f"{ACADEMY_URL}{page_path}/{post_id}",
        "id": _api_url(f"{api_path}/{post_id}"),
        "date": _date(data.get("start_time")),
        "image": data.get("cover"),
        "summary": None,
    }


def feed_items(feed: str, *, channel: str | None, hero: str | None, lang: str, size: int) -> list[dict[str, Any]]:
    """The newest ``size`` items of a feed, each as ``title``, ``link``, ``id``, ``date``, ``image``, ``summary``."""
    if feed == "news":
        from app.services.news import fetch_news

        answer = fetch_news(NewsChannelEnum(channel or NewsChannelEnum.FOR_YOU.value), search=None, tag=None, sort=NewsSortEnum.LATEST, size=size, index=1, lang=lang)
        return [_post_item(record, api_path="/api/news", page_path="/news") for record in _records(answer)]
    if feed == "videos":
        from app.services.media import fetch_videos

        answer = fetch_videos(VideoChannelEnum(channel or VideoChannelEnum.FOR_YOU.value), search=None, hero=hero, tag=None, sort=NewsSortEnum.LATEST, size=size, index=1, lang=lang)
        return [_post_item(record, api_path="/api/media/videos", page_path="/news/videos") for record in _records(answer)]
    if feed == "fan-art":
        from app.services.media import fetch_fan_art

        answer = fetch_fan_art(FanArtChannelEnum(channel or FanArtChannelEnum.NEW.value), search=None, sort=FanArtSortEnum.LATEST, size=size, index=1, lang=lang)
        return [_post_item(record, api_path="/api/media/fan-art", page_path="/news/fan-art") for record in _records(answer)]
    if feed == "patches":
        from app.services.patches import list_patches

        return [
            {
                "title": patch["title"] or f"{patch['version']} patch notes",
                "link": f"{ACADEMY_URL}/news/patches/{patch['version']}",
                "id": _api_url(patch["detail"]),
                "date": _date(patch["date"]),
                "image": patch["cover"],
                "summary": f"Patch {patch['version']}",
            }
            for patch in list_patches()[:size]
        ]
    if feed == "lore":
        from app.services.lore import fetch_feed

        lore_lang = lang if lang in {member.value for member in LoreLanguageEnum} else LoreLanguageEnum.ENGLISH.value
        answer = fetch_feed(LoreFeedEnum.NEWEST, size=size, index=1, lang=LoreLanguageEnum(lore_lang))
        items = []
        for record in _records(answer):
            detail = record.get("detail")
            if not isinstance(detail, str):
                continue
            title = record.get("title") or record.get("name") or record.get("slug")
            items.append({
                "title": str(title),
                "link": f"{ACADEMY_URL}{detail.removeprefix('/api')}",
                "id": _api_url(detail),
                "date": None,
                "image": record.get("image"),
                "summary": record.get("kind"),
            })
        return items
    raise ValueError(f"unknown feed {feed!r}")


def feed_link(feed: str, channel: str | None) -> str:
    if feed == "lore":
        return f"{ACADEMY_URL}/lore"
    page = _ACADEMY_PAGES[feed]
    return f"{ACADEMY_URL}{page}?channel={channel}" if channel and feed != "patches" else f"{ACADEMY_URL}{page}"


def _text(tag: str, value: Any) -> str:
    return f"<{tag}>{escape(str(value))}</{tag}>" if value not in (None, "") else ""


def render_rss(feed: str, items: list[dict[str, Any]], *, self_url: str, link: str, lang: str) -> str:
    entries = []
    for item in items:
        parts = [
            _text("title", item["title"]),
            _text("link", item["link"]),
            f"<guid isPermaLink=\"false\">{escape(item['id'])}</guid>",
            _text("pubDate", format_datetime(item["date"]) if item["date"] else None),
            _text("description", item["summary"]),
        ]
        if item.get("image"):
            parts.append(f"<enclosure url={quoteattr(item['image'])} type=\"image/jpeg\" length=\"0\"/>")
        entries.append("<item>" + "".join(parts) + "</item>")
    newest = max((item["date"] for item in items if item["date"]), default=None)
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel>'
        + _text("title", f"{FEED_TITLES[feed]} | Rone Arena")
        + _text("link", link)
        + _text("description", FEED_DESCRIPTIONS[feed])
        + _text("language", lang)
        + _text("lastBuildDate", format_datetime(newest) if newest else None)
        + f"<atom:link href={quoteattr(self_url)} rel=\"self\" type=\"application/rss+xml\"/>"
        + "".join(entries)
        + "</channel></rss>\n"
    )


def render_atom(feed: str, items: list[dict[str, Any]], *, self_url: str, link: str, lang: str) -> str:
    # Atom needs a date on every entry; undated items (lore) take the start of today, so the body (and its ETag)
    # stays the same all day instead of changing on every request.
    today = datetime.now(tz=UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    newest = max((item["date"] for item in items if item["date"]), default=today)
    entries = []
    for item in items:
        updated = (item["date"] or newest).isoformat()
        parts = [
            _text("title", item["title"]),
            f"<link href={quoteattr(item['link'])}/>",
            _text("id", item["id"]),
            _text("updated", updated),
            _text("summary", item["summary"]),
        ]
        if item.get("image"):
            parts.append(f"<link rel=\"enclosure\" href={quoteattr(item['image'])} type=\"image/jpeg\"/>")
        entries.append("<entry>" + "".join(parts) + "</entry>")
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<feed xmlns="http://www.w3.org/2005/Atom" xml:lang={quoteattr(lang)}>'
        + _text("title", f"{FEED_TITLES[feed]} | Rone Arena")
        + _text("subtitle", FEED_DESCRIPTIONS[feed])
        + f"<link href={quoteattr(link)}/>"
        + f"<link rel=\"self\" href={quoteattr(self_url)} type=\"application/atom+xml\"/>"
        + _text("id", self_url)
        + _text("updated", newest.isoformat())
        + "<author><name>Rone Arena API</name></author>"
        + "".join(entries)
        + "</feed>\n"
    )
