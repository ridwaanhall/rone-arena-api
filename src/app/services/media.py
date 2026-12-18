"""The official site's video page, fan art page and home page banners.

All three come from the news source (`services/news.py`):

- Videos are posts of kind `video` in the video page's five channels, with the same list and detail fields as a news
  post. A hero filter needs the hero's record id in the hero list, not its game id, so the game id is looked up first.
- Fan art posts are pictures in the fan art page's five channels. Their `body` is only `<img>` tags, so it is
  answered as an `images` list (https, without the sizing query, through the image proxy) with the width and height
  the query carried. Titles lose the broken characters (U+FFFD) the source stores in place of some emoji.
- Banners are the home page carousel: their own object in the same source, one picture per language with a link.
  A link to a post of the official site also comes back as `target`: the API path that answers that post.
"""
from __future__ import annotations

import html
import re
from typing import Any
from urllib.parse import parse_qs, parse_qsl, urlencode, urlsplit, urlunsplit

from app.core.enums import (
    FanArtChannelEnum,
    FanArtSortEnum,
    NewsSortEnum,
    VideoChannelEnum,
)
from app.core.exceptions import AppError
from app.core.images import WSRV_HOST, wsrv_url
from app.core.security import UpstreamProvider
from app.services.heroes import HERO_LIST, fetch_hero_post, require_hero_id
from app.services.news import (
    LIST_FIELDS,
    SORTS,
    _post,
    fetch_feed,
    fetch_post,
    with_proxied_body,
    with_record,
)
from app.services.source import build_query, eq, has_any_of
from app.utils.ttl_cache import ttl_cache

VIDEO_CHANNEL_TOKENS: dict[VideoChannelEnum, str] = {
    VideoChannelEnum.FOR_YOU: "video_channel_for_you",
    VideoChannelEnum.HOT: "video_channel_hot",
    VideoChannelEnum.HEROES: "video_channel_heroes",
    VideoChannelEnum.PATCH: "video_channel_patch",
    VideoChannelEnum.SKINS: "video_channel_skins",
}
FAN_ART_CHANNEL_TOKENS: dict[FanArtChannelEnum, str] = {
    FanArtChannelEnum.NEW: "fan_art_channel_new",
    FanArtChannelEnum.ILLUSTRATION: "fan_art_channel_illustration",
    FanArtChannelEnum.DESIGN: "fan_art_channel_design",
    FanArtChannelEnum.COMICS: "fan_art_channel_comics",
    FanArtChannelEnum.FUN_CORNER: "fan_art_channel_fun_corner",
}
BANNER_OBJECT = "banner_object"

VIDEO_LIST_FIELDS = LIST_FIELDS
VIDEO_DETAIL_FIELDS = [*LIST_FIELDS, "brief", "body", "author", "video", "hero"]
# The fan art page asks for these; named so the source's internal fields stay out.
FAN_ART_FIELDS = ["id", "channel", "title", "cover", "author", "dynamic.views", "body"]
BANNER_FIELDS = ["id", "picture", "url", "link", "start_time", "sort"]
BANNER_LIMIT = 50

_VIDEO_ONLY = [eq("kind", "video")]
_IMG_SRC = re.compile(r'<img\b[^>]*?\bsrc\s*=\s*"([^"]+)"', re.IGNORECASE)
_TAG = re.compile(r"<[^>]+>")
_BROKEN = "\ufffd"


def video_channel_id(channel: VideoChannelEnum) -> int:
    return UpstreamProvider.get_int(VIDEO_CHANNEL_TOKENS[channel])


def fan_art_channel_id(channel: FanArtChannelEnum) -> int:
    return UpstreamProvider.get_int(FAN_ART_CHANNEL_TOKENS[channel])


def _not_found(code: str, message: str) -> AppError:
    return AppError(status_code=404, code=code, message=message)


# ------------------------------------------------------------------------------------------------- videos


@ttl_cache(3600)
def hero_record_id(hero_id: int) -> int:
    """The hero's record id in the hero list, which is what a video's `hero` list holds."""
    answer = fetch_hero_post(HERO_LIST, build_query(1, 1, filters=[eq("hero_id", hero_id)], fields=["hero_id", "id"]), "en")
    data = answer.get("data") if isinstance(answer, dict) else None
    records = data.get("records") if isinstance(data, dict) else None
    record_id = records[0].get("id") if isinstance(records, list) and records and isinstance(records[0], dict) else None
    if not isinstance(record_id, int):
        raise _not_found("HERO_NOT_FOUND", f"No hero with id {hero_id}.")
    return record_id


def fetch_videos(
    channel: VideoChannelEnum,
    *,
    search: str | None,
    hero: str | None,
    tag: int | None,
    sort: NewsSortEnum,
    size: int,
    index: int,
    lang: str,
) -> Any:
    filters = list(_VIDEO_ONLY)
    if hero is not None:
        filters.append(has_any_of("hero", [hero_record_id(require_hero_id(hero, lang))]))
    if tag is not None:
        filters.append(has_any_of("tag", [tag]))
    return fetch_feed(
        video_channel_id(channel),
        search=search,
        sort=sort,
        size=size,
        index=index,
        lang=lang,
        fields=VIDEO_LIST_FIELDS,
        filters=filters,
    )


def fetch_video(video_id: int, lang: str) -> Any:
    """One video of the video page, or 404 ``VIDEO_NOT_FOUND``."""
    answer, record = fetch_post(
        video_id,
        channels=[video_channel_id(channel) for channel in VideoChannelEnum],
        fields=VIDEO_DETAIL_FIELDS,
        lang=lang,
        not_found=_not_found("VIDEO_NOT_FOUND", f"No video with id {video_id} on the official video page."),
        filters=_VIDEO_ONLY,
    )
    if record is None:
        return answer
    return with_record(answer, with_proxied_body(record))


# ------------------------------------------------------------------------------------------------ fan art


def _https(url: str) -> str:
    url = html.unescape(url.strip())
    if url.startswith("//"):
        return "https:" + url
    return url


def _size(query: str) -> tuple[int | None, int | None]:
    """Width and height from the picture's sizing query: `w=3464&h=3464&c=868e92` or `w=1080-1350-0d090a`."""
    params = parse_qs(query)
    width = (params.get("w") or [""])[0]
    height = (params.get("h") or [""])[0]
    if "-" in width and not height:
        width, height, *_ = [*width.split("-"), ""]
    return (int(width) if width.isdigit() else None, int(height) if height.isdigit() else None)


def picture(url: str) -> dict[str, Any]:
    """One fan art picture: https, without its sizing query, through the image proxy, with the size the query gave."""
    parts = urlsplit(_https(url))
    if parts.hostname == WSRV_HOST:
        # Already proxied (the shared JSON rewrite does that to URLs with a file extension).
        return {"url": parts.geturl(), "width": None, "height": None}
    width, height = _size(parts.query)
    bare = parts._replace(query="", fragment="").geturl()
    return {"url": wsrv_url(bare, image=True), "width": width, "height": height}


def fan_art_title(title: Any) -> Any:
    if not isinstance(title, str):
        return title
    text = title.replace(_BROKEN, "").replace("\r\n", "\n").replace("\r", "\n")
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def fan_art_record(record: dict[str, Any]) -> dict[str, Any]:
    """A fan art post with its pictures as an `images` list in place of the HTML `body`."""
    record_data = record.get("data") if isinstance(record.get("data"), dict) else {}
    body = record_data.get("body") if isinstance(record_data.get("body"), str) else ""
    shaped: dict[str, Any] = {key: value for key, value in record_data.items() if key != "body"}
    shaped["title"] = fan_art_title(record_data.get("title"))
    shaped["images"] = [picture(src) for src in _IMG_SRC.findall(body)]
    text = " ".join(html.unescape(_TAG.sub(" ", body)).split())
    if text:
        shaped["text"] = text
    if isinstance(record_data.get("cover"), str):
        shaped["cover"] = picture(record_data["cover"])["url"]
    author = record_data.get("author")
    if isinstance(author, dict) and isinstance(author.get("avatar"), str):
        shaped["author"] = {**author, "avatar": wsrv_url(_https(author["avatar"]))}
    return {**record, "data": shaped}


def _with_fan_art_records(answer: Any) -> Any:
    if not isinstance(answer, dict) or answer.get("code") not in (None, 0) or not isinstance(answer.get("data"), dict):
        return answer
    data = answer["data"]
    records = data.get("records")
    if not isinstance(records, list):
        return answer
    shaped = [fan_art_record(record) if isinstance(record, dict) else record for record in records]
    return {**answer, "data": {**data, "records": shaped}}


def fetch_fan_art(
    channel: FanArtChannelEnum,
    *,
    search: str | None,
    sort: FanArtSortEnum,
    size: int,
    index: int,
    lang: str,
) -> Any:
    answer = fetch_feed(
        fan_art_channel_id(channel), search=search, sort=NewsSortEnum(sort.value), size=size, index=index, lang=lang, fields=FAN_ART_FIELDS
    )
    return _with_fan_art_records(answer)


def fetch_fan_art_post(post_id: int, lang: str) -> Any:
    """One fan art post, or 404 ``FAN_ART_NOT_FOUND``."""
    answer, record = fetch_post(
        post_id,
        channels=[fan_art_channel_id(channel) for channel in FanArtChannelEnum],
        fields=FAN_ART_FIELDS,
        lang=lang,
        not_found=_not_found("FAN_ART_NOT_FOUND", f"No fan art post with id {post_id} on the official fan art page."),
    )
    if record is None:
        return answer
    return with_record(answer, fan_art_record(record))


# ------------------------------------------------------------------------------------------------ banners

# Official site pages a banner can open, and the API path that answers the same post.
_TARGETS = (("videoid", "video", "/api/media/videos/{}"), ("newsid", "news", "/api/news/{}"))


def banner_target(url: Any) -> dict[str, Any] | None:
    """The post a banner opens, as `{"type", "id", "path"}`, when its link names a video or news post."""
    if not isinstance(url, str):
        return None
    query = parse_qs(urlsplit(url).query)
    for key, kind, path in _TARGETS:
        value = (query.get(key) or [""])[0]
        if value.isdigit():
            return {"type": kind, "id": int(value), "path": path.format(value)}
    return None


def official_link(url: Any) -> Any:
    """A banner's link to the official site without the channel id it carries (the page opens the same without it)."""
    if not isinstance(url, str) or "channelid=" not in url:
        return url
    parts = urlsplit(url)
    query = [(key, value) for key, value in parse_qsl(parts.query, keep_blank_values=True) if key.lower() != "channelid"]
    return urlunsplit(parts._replace(query=urlencode(query)))


def fetch_banners(lang: str) -> Any:
    """The home page carousel in the site's own order, each banner with the post it opens."""
    payload = build_query(
        BANNER_LIMIT,
        1,
        filters=[{"field": "picture.(i18n)", "operator": "notEmpty"}],
        sorts=SORTS[NewsSortEnum.LATEST],
        fields=BANNER_FIELDS,
        object=[UpstreamProvider.get_int(BANNER_OBJECT)],
    )
    answer = _post(payload, lang)
    if not isinstance(answer, dict) or answer.get("code") not in (None, 0) or not isinstance(answer.get("data"), dict):
        return answer
    data = answer["data"]
    records = data.get("records") if isinstance(data.get("records"), list) else []
    shaped = []
    for record in records:
        if not isinstance(record, dict):
            continue
        record_data = record.get("data") if isinstance(record.get("data"), dict) else {}
        url = record_data.get("url")
        shaped.append({**record, "data": {**record_data, "url": official_link(url), "target": banner_target(url)}})
    return {**answer, "data": {**data, "records": shaped}}
