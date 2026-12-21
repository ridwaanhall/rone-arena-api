"""The game's official news page: For You, Patch, Events, Esports and Bulletin.

It is the same content source as the hero data (`post_source` under the hero base path), queried with the news
object and one channel. Without a channel filter the source also returns community posts, so every query, the
single article included, is limited to the five official channels.

Search text goes into a `contain` filter. The source reads a value wrapped in slashes (`/.../`) as a regular
expression and anything else as plain text (case-insensitive), so the outer slashes are stripped: callers search
text, never send a pattern for the game's server to run.
"""
from __future__ import annotations

import html
import re
from typing import Any

from app.core.enums import NewsChannelEnum, NewsSortEnum
from app.core.exceptions import AppError
from app.core.images import wsrv_url
from app.core.security import BasePathProvider, UpstreamProvider
from app.services.source import build_query, eq, has_any_of, post_source, sort_by, where

# Names looked up in `UpstreamProvider`.
NEWS_SOURCE = "news"
NEWS_OBJECT = "news_object"
CHANNEL_TOKENS: dict[NewsChannelEnum, str] = {
    NewsChannelEnum.FOR_YOU: "news_channel_for_you",
    NewsChannelEnum.PATCH: "news_channel_patch",
    NewsChannelEnum.EVENTS: "news_channel_events",
    NewsChannelEnum.ESPORTS: "news_channel_esports",
    NewsChannelEnum.BULLETIN: "news_channel_bulletin",
}

# What the news page itself asks for in a list.
LIST_FIELDS = ["id", "channel", "kind", "dynamic.views", "cover", "start_time", "tag", "title"]
# One article: the list fields plus its text. Named explicitly so the source's internal fields (staff user names,
# internal captions, link ids) never reach an answer.
DETAIL_FIELDS = [*LIST_FIELDS, "brief", "body", "author", "video", "hero"]

SORTS: dict[NewsSortEnum, list[dict[str, Any]]] = {
    # The news page's own order: pinned posts first, then newest.
    NewsSortEnum.LATEST: [sort_by("sort", "desc"), sort_by("start_time", "desc")],
    NewsSortEnum.POPULAR: [sort_by("dynamic.views", "desc"), sort_by("start_time", "desc")],
    NewsSortEnum.OLDEST: [sort_by("start_time", "asc")],
}

SEARCH_MAX_LENGTH = 100
_ANY_TITLE = "/.*/"
_IMG_SRC = re.compile(r'(<img\b[^>]*?\bsrc=")([^"]+)(")', re.IGNORECASE)


def channel_id(channel: NewsChannelEnum) -> int:
    return UpstreamProvider.get_int(CHANNEL_TOKENS[channel])


def official_channel_ids() -> list[int]:
    return [channel_id(channel) for channel in NewsChannelEnum]


def search_text(raw: str | None) -> str | None:
    """Plain search text, or None for no search. Outer slashes go, so the source never reads it as a pattern."""
    if raw is None:
        return None
    text = raw.strip().strip("/").strip()
    return text or None


def _post(payload: dict[str, Any], lang: str) -> Any:
    return post_source(BasePathProvider.get_base_path(), UpstreamProvider.get(NEWS_SOURCE), payload, lang)


def _title_filters(search: str | None) -> list[dict[str, Any]]:
    # Only posts with a title in the asked language, as on the news page; the search narrows that title.
    return [where("title.(i18n)", "contain", search or _ANY_TITLE), {"field": "title.(i18n)", "operator": "notEmpty"}]


def fetch_feed(
    channel: int,
    *,
    search: str | None,
    sort: NewsSortEnum,
    size: int,
    index: int,
    lang: str,
    fields: list[str],
    filters: list[dict[str, Any]] | None = None,
) -> Any:
    """One channel of a page built on the news source (news, videos, fan art), as that page asks for it."""
    payload = build_query(
        size,
        index,
        filters=[has_any_of("channel", [channel]), *(filters or []), *_title_filters(search_text(search))],
        sorts=SORTS[sort],
        fields=fields,
        object=[UpstreamProvider.get_int(NEWS_OBJECT)],
    )
    return _post(payload, lang)


def fetch_news(
    channel: NewsChannelEnum,
    *,
    search: str | None,
    tag: int | None,
    sort: NewsSortEnum,
    size: int,
    index: int,
    lang: str,
) -> Any:
    filters = [has_any_of("tag", [tag])] if tag is not None else []
    return fetch_feed(
        channel_id(channel), search=search, sort=sort, size=size, index=index, lang=lang, fields=LIST_FIELDS, filters=filters
    )


def _proxy_body_images(body: Any) -> Any:
    if not isinstance(body, str):
        return body
    return _IMG_SRC.sub(lambda match: match.group(1) + wsrv_url(html.unescape(match.group(2))) + match.group(3), body)


def fetch_post(
    post_id: int,
    *,
    channels: list[int],
    fields: list[str],
    lang: str,
    not_found: AppError,
    filters: list[dict[str, Any]] | None = None,
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """One post of the news source that sits in one of ``channels``, or raises ``not_found``.

    Returns the answer and its only record; the record is None when the game's server reported its own error (HTTP 200
    and a non-zero code), which is passed on as the other endpoints do.
    """
    payload = build_query(
        1,
        1,
        filters=[eq("id", post_id), has_any_of("channel", channels), *(filters or [])],
        fields=fields,
        object=[UpstreamProvider.get_int(NEWS_OBJECT)],
    )
    answer = _post(payload, lang)
    if not isinstance(answer, dict) or answer.get("code") not in (None, 0):
        return answer, None
    data = answer.get("data") if isinstance(answer.get("data"), dict) else {}
    records = data.get("records")
    if not records:
        raise not_found
    return answer, records[0]


def with_record(answer: dict[str, Any], record: dict[str, Any]) -> dict[str, Any]:
    """The answer with ``record`` as its only entry. Cached answers are shared objects (`core/upstream_cache.py`), so
    a new one is built rather than the old one edited."""
    data = answer.get("data") if isinstance(answer.get("data"), dict) else {}
    return {**answer, "data": {**data, "records": [record], "total": 1}}


def with_proxied_body(record: dict[str, Any]) -> dict[str, Any]:
    record_data = record.get("data") if isinstance(record.get("data"), dict) else {}
    return {**record, "data": {**record_data, "body": _proxy_body_images(record_data.get("body"))}}


def fetch_news_detail(news_id: int, lang: str) -> dict[str, Any]:
    """One article from an official channel, or 404 ``NEWS_NOT_FOUND``."""
    not_found = AppError(
        status_code=404,
        code="NEWS_NOT_FOUND",
        message=f"No news article with id {news_id} in the official channels.",
    )
    answer, record = fetch_post(news_id, channels=official_channel_ids(), fields=DETAIL_FIELDS, lang=lang, not_found=not_found)
    if record is None:
        return answer
    return with_record(answer, with_proxied_body(record))
