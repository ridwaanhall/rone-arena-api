"""One search across heroes, items, battle spells, emblems, news and videos.

Heroes, items, spells and emblems are matched here against lists this API already fetches and caches (the same
queries as their own endpoints, so they share `upstream_cache`); news and videos are searched by the source itself
(their titles), one query each. Results are ranked exact name first, then names that start with the text, then the
rest, and each one says where its full data is.
"""
from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any

from app.core.enums import (
    NewsChannelEnum,
    NewsSortEnum,
    SearchTypeEnum,
    VideoChannelEnum,
)
from app.services.heroes import HERO_LIST, fetch_hero_post, normalize_hero_name
from app.services.source import build_query, sort_by

MAX_LIST_SIZE = 250


def _records(answer: Any) -> list[dict[str, Any]]:
    data = answer.get("data") if isinstance(answer, dict) else None
    records = data.get("records") if isinstance(data, dict) else None
    return [record for record in records if isinstance(record, dict)] if isinstance(records, list) else []


def _rank(name: str, query: str) -> int | None:
    """0 for the same name, 1 when the name starts with the text, 2 when it contains it, None otherwise."""
    name_key, query_key = normalize_hero_name(name), normalize_hero_name(query)
    if not name_key or not query_key:
        return None
    if name_key == query_key:
        return 0
    if name_key.startswith(query_key):
        return 1
    if query_key in name_key:
        return 2
    return None


def _match(rows: Iterable[dict[str, Any]], query: str, limit: int) -> list[dict[str, Any]]:
    ranked = [(rank, row) for row in rows if row.get("name") and (rank := _rank(str(row["name"]), query)) is not None]
    ranked.sort(key=lambda pair: (pair[0], str(pair[1]["name"]).lower()))
    return [row for _, row in ranked[:limit]]


def _heroes(lang: str) -> list[dict[str, Any]]:
    # The same query as `get_hero_index`, so the hero list is fetched once for both.
    payload = build_query(10000, 1, sorts=[sort_by("hero_id", "desc")], fields=["hero_id", "hero.data.head", "hero.data.name", "hero.data.smallmap"])
    rows = []
    for record in _records(fetch_hero_post(HERO_LIST, payload, lang)):
        data = record.get("data") if isinstance(record.get("data"), dict) else {}
        hero = ((data.get("hero") or {}).get("data") or {}) if isinstance(data.get("hero"), dict) else {}
        hero_id = data.get("hero_id")
        rows.append({
            "type": "hero",
            "id": hero_id,
            "name": hero.get("name"),
            "image": hero.get("head") or hero.get("smallmap"),
            "detail": f"/api/heroes/{hero_id}",
        })
    return rows


def _items(lang: str) -> list[dict[str, Any]]:
    from app.services.academy import ACADEMY_EQUIPMENT, fetch_academy_post

    rows = []
    for record in _records(fetch_academy_post(ACADEMY_EQUIPMENT, build_query(MAX_LIST_SIZE, 1, filters=[], sorts=[]), lang)):
        data = record.get("data") if isinstance(record.get("data"), dict) else {}
        rows.append({"type": "item", "id": data.get("equipid"), "name": data.get("equipname"), "image": data.get("equipicon"), "detail": "/api/academy/equipment"})
    return rows


def _spells(lang: str) -> list[dict[str, Any]]:
    from app.services.academy import ACADEMY_SPELLS, fetch_academy_post

    rows = []
    for record in _records(fetch_academy_post(ACADEMY_SPELLS, build_query(MAX_LIST_SIZE, 1, filters=[], sorts=[]), lang)):
        data = record.get("data") if isinstance(record.get("data"), dict) else {}
        skill = data.get("__data") if isinstance(data.get("__data"), dict) else {}
        rows.append({"type": "spell", "id": skill.get("skillid"), "name": skill.get("skillname"), "image": skill.get("skillicon"), "detail": "/api/academy/spells"})
    return rows


def _emblems(lang: str) -> list[dict[str, Any]]:
    from app.services.academy import ACADEMY_EMBLEMS, fetch_academy_post

    rows = []
    for record in _records(fetch_academy_post(ACADEMY_EMBLEMS, build_query(MAX_LIST_SIZE, 1, filters=[], sorts=[]), lang)):
        data = record.get("data") if isinstance(record.get("data"), dict) else {}
        skill = data.get("emblemskill") if isinstance(data.get("emblemskill"), dict) else {}
        # `giftid` is the talent's id in the emblem list (what a talent page is keyed by); `skill_id` is its skill.
        rows.append({
            "type": "emblem",
            "id": data.get("giftid"),
            "skill_id": skill.get("skillid"),
            "name": skill.get("skillname"),
            "image": skill.get("skillicon"),
            "detail": "/api/academy/emblems",
        })
    return rows


def _posts(answer: Any, kind: str, api_path: str, limit: int) -> list[dict[str, Any]]:
    rows = []
    for record in _records(answer)[:limit]:
        data = record.get("data") if isinstance(record.get("data"), dict) else {}
        title = data.get("title")
        rows.append({
            "type": kind,
            "id": record.get("id"),
            "name": title.strip() if isinstance(title, str) else title,
            "image": data.get("cover"),
            "date": data.get("start_time"),
            "detail": f"{api_path}/{record.get('id')}",
        })
    return rows


def _news(query: str, lang: str, limit: int) -> list[dict[str, Any]]:
    from app.services.news import fetch_news

    answer = fetch_news(NewsChannelEnum.FOR_YOU, search=query, tag=None, sort=NewsSortEnum.LATEST, size=limit, index=1, lang=lang)
    return _posts(answer, "news", "/api/news", limit)


def _videos(query: str, lang: str, limit: int) -> list[dict[str, Any]]:
    from app.services.media import fetch_videos

    answer = fetch_videos(VideoChannelEnum.FOR_YOU, search=query, hero=None, tag=None, sort=NewsSortEnum.LATEST, size=limit, index=1, lang=lang)
    return _posts(answer, "video", "/api/media/videos", limit)


_LISTS: dict[SearchTypeEnum, Callable[[str], list[dict[str, Any]]]] = {
    SearchTypeEnum.HEROES: _heroes,
    SearchTypeEnum.ITEMS: _items,
    SearchTypeEnum.SPELLS: _spells,
    SearchTypeEnum.EMBLEMS: _emblems,
}
_POSTS: dict[SearchTypeEnum, Callable[[str, str, int], list[dict[str, Any]]]] = {
    SearchTypeEnum.NEWS: _news,
    SearchTypeEnum.VIDEOS: _videos,
}


def search(query: str, *, types: list[SearchTypeEnum], lang: str, limit: int) -> dict[str, Any]:
    query = query.strip()
    results: dict[str, list[dict[str, Any]]] = {}
    for kind in SearchTypeEnum:
        if kind not in types:
            continue
        if kind in _LISTS:
            results[kind.value] = _match(_LISTS[kind](lang), query, limit)
        else:
            results[kind.value] = _POSTS[kind](query, lang, limit)
    return {
        "code": 0,
        "message": "OK",
        "data": {"query": query, "total": sum(len(rows) for rows in results.values()), "results": results},
    }
