"""The game's lore site: hero stories, regions, collections (side stories, teasers, comics), the metaverse and the
themed event pages.

The lore site is a separate API from the content source (its base URL is the `lore_base` token in
`UpstreamProvider`). It takes form-encoded POSTs (plus a few GETs) and the site always appends an empty `token=`, so
we do too. Its answers are reshaped here into one consistent form:

- Several fields arrive as JSON inside a string (`pageData`, `info`, `languageList`); they are decoded.
- Images are protocol-relative (`//host/file.jpg?w=690-388-xxxx`) with a sizing query the lore site removes before
  showing them (`delImgSrcParams`); we add `https:`, drop the query, and proxy them through wsrv like every image.
- Text arrives as blocks (`[{"type": "text", "content": ...}]`); every block becomes `{"type": "text", "text": ...}`
  or `{"type": "image", "image": ...}` (`content_blocks`).
- Texts are written in the lore site's editor, so some carry HTML: italics (`<i style=...>`), line breaks, entities and
  pictures placed inside a paragraph (`<img src=...>`). Every text is plain: tags are removed, breaks become newlines,
  entities are decoded, and an inline picture becomes an image block of its own between the text around it
  (`plain_text`, `text_blocks`). The editor also writes `</br>` for a break and sometimes `//////host/...` for a picture.
- The lore site's language codes differ from ours (Malay is `my`, Portuguese `pt_BR`); `LANGUAGE_CODES` maps them.
  Codes it does not know silently fall back to English, so only the five languages the site offers are accepted.
  Its own per-item language lists are left out: they say `en, id` even for texts it also serves in Portuguese.

Only public reads are used. The lore site also has a quiz, "like" buttons, sign-in records and a profile, all of
which need a game account; they are left out on purpose. Its comic reader (`getData` with `type=comic`) is retired:
every hero answers "not found" there, and comics are served as collections instead.
"""
from __future__ import annotations

import html
import json
import re
from typing import Any

from app.core.enums import (
    LoreCollectionTabEnum,
    LoreEventEnum,
    LoreFeedEnum,
    LoreLanguageEnum,
    LoreSortEnum,
)
from app.core.exceptions import AppError
from app.core.http import UpstreamHeaderBuilder, request_form, request_json
from app.core.images import WSRV_HOST, wsrv_url
from app.core.security import UpstreamProvider
from app.core.upstream_cache import upstream_cache

BASE_TOKEN = "lore_base"
SITE_URL = "https://play.mobilelegends.com/lore"

# Our language code -> the lore site's.
LANGUAGE_CODES: dict[LoreLanguageEnum, str] = {
    LoreLanguageEnum.ENGLISH: "en",
    LoreLanguageEnum.INDONESIAN: "id",
    LoreLanguageEnum.MALAY: "my",
    LoreLanguageEnum.PORTUGUESE: "pt_BR",
    LoreLanguageEnum.SPANISH: "es",
}

FEED_TYPES = {LoreFeedEnum.NEWEST: 1, LoreFeedEnum.HOTTEST: 2}
COLLECTION_TABS = {
    LoreCollectionTabEnum.ALL: 0,
    LoreCollectionTabEnum.SIDE_STORY: 1,
    LoreCollectionTabEnum.TEASER: 2,
    LoreCollectionTabEnum.COMIC: 3,
}
COLLECTION_SORTS = {LoreSortEnum.NEWEST: 1, LoreSortEnum.OLDEST: 2, LoreSortEnum.HOTTEST: 3}
# A collection's own `type`.
COLLECTION_TYPES = {1: "side-story", 2: "teaser", 3: "comic"}
# A home item's `type_id`.
FEED_KINDS = {1: "hero", 2: "region", 3: "collection"}
# The hero list ignores any page size: always 15, pages counted from 0.
HERO_PAGE_SIZE = 15
# "Likes" are kept per kind; heroes and themed pages always answer 0, collections have real counts.
_LIKE_KIND_COLLECTION = 3


# --- talking to the lore site ------------------------------------------------------------------------------------

def _headers() -> dict[str, str]:
    return {
        "User-Agent": UpstreamHeaderBuilder.get_random_user_agent(),
        "Accept": "application/json, text/plain, */*",
        "Content-Type": "application/x-www-form-urlencoded",
        "Origin": "https://play.mobilelegends.com",
        "Referer": "https://play.mobilelegends.com/",
        "DNT": "1",
    }


def _call(path: str, form: dict[str, Any], *, method: str = "POST") -> Any:
    """One lore call, through the shared upstream cache (fresh 10 minutes, stale up to a day when it fails)."""
    url = UpstreamProvider.get(BASE_TOKEN) + path

    def load() -> Any:
        if method == "GET":
            return request_json(method="GET", url=url, params=form, headers=_headers())
        # The lore site sends an empty token with every POST, signed in or not.
        return request_form(url=url, method="POST", headers=_headers(), payload={**form, "token": ""})

    key = ("lore", method, path, json.dumps(form, sort_keys=True, separators=(",", ":")))
    return upstream_cache.get(key, load)


def _data(answer: Any, *, missing: str) -> Any:
    """The `data` of a lore answer; its own 404 becomes ours, any other error a 503."""
    if not isinstance(answer, dict):
        raise AppError(status_code=502, code="UPSTREAM_INVALID_RESPONSE", message="Failed to fetch data", details="Unexpected lore answer")
    code = answer.get("code")
    if code == 404:
        raise _not_found(missing)
    if code not in (None, 0):
        raise AppError(
            status_code=503,
            code="UPSTREAM_UNAVAILABLE",
            message="The lore is not available from the game's server right now.",
            details={"upstream_code": code, "upstream_message": answer.get("message") or answer.get("msg")},
        )
    return answer.get("data")


def _not_found(what: str) -> AppError:
    return AppError(status_code=404, code="LORE_NOT_FOUND", message=f"{what} was not found in the lore.")


def _ok(data: Any) -> dict[str, Any]:
    return {"code": 0, "message": "OK", "data": data}


def lore_lang(lang: LoreLanguageEnum) -> str:
    return LANGUAGE_CODES[lang]


# --- reshaping ---------------------------------------------------------------------------------------------------

def _decode(value: Any) -> Any:
    """Fields the lore site sends as JSON inside a string."""
    if isinstance(value, str) and value[:1] in ("[", "{"):
        try:
            return json.loads(value)
        except ValueError:
            return value
    return value


def _url(value: Any) -> str | None:
    """An absolute https URL, or None for an empty one."""
    if not isinstance(value, str) or not value.strip():
        return None
    url = value.strip()
    if url.startswith("//"):
        url = "https://" + url.lstrip("/")  # some editor pictures have extra slashes (`//////host/...`)
    return url


def image(value: Any) -> str | None:
    """An image URL without the lore site's sizing query, through the image proxy."""
    url = _url(value)
    if url is None:
        return None
    if url.startswith(f"https://{WSRV_HOST}/"):
        return url  # already proxied (`core/http` proxies absolute URLs on the way in)
    return wsrv_url(url.split("?", 1)[0])


def media(value: Any) -> str | None:
    """Audio and other files: absolute, without the query, never proxied."""
    url = _url(value)
    return url.split("?", 1)[0] if url else None


_DROPPED = re.compile(r"<(script|style|iframe|object|embed|noscript)\b.*?</\1\s*>", re.I | re.S)
_IMG = re.compile(r"<img\b[^>]*>", re.I)
_SRC = re.compile(r"""\bsrc\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))""", re.I)
_BREAK = re.compile(r"<\s*/?\s*br\s*/?\s*>|<\s*/\s*(?:p|div|li|h[1-6]|tr|blockquote|section)\s*>", re.I)
_TAG = re.compile(r"<!--.*?-->|<\s*/?\s*[a-zA-Z][a-zA-Z0-9-]*(?:\s[^<>]*)?/?\s*>", re.S)


def plain_text(value: Any) -> str | None:
    """A lore text without its HTML: tags (and inline pictures) removed, breaks as newlines, entities decoded."""
    if not isinstance(value, str):
        return None
    text = _DROPPED.sub("", value)
    text = _IMG.sub("", text)
    text = _BREAK.sub("\n", text)
    text = _TAG.sub("", text)
    text = html.unescape(text).replace("\xa0", " ").replace("\r", "")
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.split("\n")]
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
    return text or None


_text = plain_text


def text_blocks(value: Any) -> list[dict[str, Any]]:
    """One text, as text blocks with each inline `<img>` split out into an image block where it stood."""
    if not isinstance(value, str):
        return []
    blocks: list[dict[str, Any]] = []
    position = 0
    for match in _IMG.finditer(value):
        text = plain_text(value[position:match.start()])
        if text:
            blocks.append({"type": "text", "text": text})
        source = _SRC.search(match.group(0))
        url = image(next((group for group in source.groups() if group), None)) if source else None
        if url:
            blocks.append({"type": "image", "image": url})
        position = match.end()
    text = plain_text(value[position:])
    if text:
        blocks.append({"type": "text", "text": text})
    return blocks


def _int(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def content_blocks(blocks: Any) -> list[dict[str, Any]]:
    """`[{type, content}]` (or the event pages' `[{show_type, text, img, img_big}]`) as text and image blocks."""
    result: list[dict[str, Any]] = []
    for block in _decode(blocks) or []:
        if not isinstance(block, dict):
            continue
        kind = block.get("type") or block.get("show_type")
        if kind == "text":
            result.extend(text_blocks(block.get("content") if "content" in block else block.get("text")))
        elif kind in ("img", "image"):
            url = image(block.get("content") if "content" in block else block.get("img"))
            if url:
                item: dict[str, Any] = {"type": "image", "image": url}
                if block.get("img_big"):
                    item["image_large"] = image(block.get("img_big"))
                result.append(item)
        elif kind:
            result.append({"type": str(kind), "value": block.get("content")})
    return result


def _hero_path(slug: str) -> str:
    return f"/api/lore/heroes/{slug}"


def _region_path(slug: str) -> str:
    return f"/api/lore/regions/{slug}"


def _collection_path(collection_id: Any) -> str:
    return f"/api/lore/collections/{collection_id}"


def _feed_item(raw: dict[str, Any]) -> dict[str, Any]:
    """A home page card (banner, newest, hottest): a hero, a region or a collection."""
    kind = FEED_KINDS.get(_int(raw.get("type_id")) or 0, "unknown")
    slug = str(raw.get("url_name") or raw.get("id"))
    item: dict[str, Any] = {
        "id": _int(raw.get("id")),
        "kind": kind,
        "slug": slug,
        "title": _text(raw.get("desc")),
        "name": None,
        "collection_type": None,
        "image": image(raw.get("thumb")),
        "detail": None,
    }
    if kind == "hero":
        item["name"] = _text(raw.get("name"))
        item["detail"] = _hero_path(slug)
    elif kind == "region":
        item["name"] = _text(raw.get("name"))
        item["detail"] = _region_path(slug)
    elif kind == "collection":
        # For a collection the lore site puts the collection's type in `name` (and `business_type_id`).
        item["collection_type"] = COLLECTION_TYPES.get(_int(raw.get("name")) or _int(raw.get("business_type_id")) or 0)
        item["detail"] = _collection_path(item["id"])
    return item


def _page(items: list[Any], *, index: int, size: int, has_more: bool | None = None) -> dict[str, Any]:
    # The lore site gives no totals: a full page means there may be more.
    more = len(items) >= size if has_more is None else has_more
    return {"index": index, "size": size, "count": len(items), "has_more": more, "records": items}


# --- home --------------------------------------------------------------------------------------------------------

def _config(lang: LoreLanguageEnum) -> dict[str, Any]:
    data = _data(_call("/index/config", {"lang": lore_lang(lang)}), missing="The lore home page")
    return data if isinstance(data, dict) else {}


def fetch_home(lang: LoreLanguageEnum) -> dict[str, Any]:
    """The home page's banners and featured pages."""
    banners = _data(_call("/index/bannerList", {"lang": lore_lang(lang)}), missing="The lore home page") or []
    config = _config(lang)
    featured = []
    for raw in _decode(config.get("hero_banner")) or []:
        route = str(raw.get("route_url") or "")
        event = next((event for event in LoreEventEnum if _EVENT_ROUTES[event].lower() == route.lower()), None)
        featured.append({
            "title": _text(raw.get("link_url")),
            "image": image(raw.get("pic_url")),
            "event": event.value if event else None,
            "detail": f"/api/lore/events/{event.value}" if event else None,
        })
    special = _int(config.get("special_album_id"))
    return _ok({
        "banners": [_feed_item(raw) for raw in banners if isinstance(raw, dict)],
        "featured": featured,
        "special_collection": {"id": special, "detail": _collection_path(special)} if special else None,
        "sections": {
            "feed": "/api/lore/feed",
            "heroes": "/api/lore/heroes",
            "regions": "/api/lore/regions",
            "collections": "/api/lore/collections",
            "metaverse": "/api/lore/metaverse",
        },
    })


def fetch_feed(tab: LoreFeedEnum, *, size: int, index: int, lang: LoreLanguageEnum) -> dict[str, Any]:
    """The home page's Newest and Hottest lists."""
    form = {"type": FEED_TYPES[tab], "page": index, "page_size": size, "lang": lore_lang(lang)}
    raw = _data(_call("/index/list", form), missing="The lore feed") or []
    # Hottest pages come back short (the site drops some cards after paging) and can list a card twice, so repeats
    # are dropped and only an empty page ends the list.
    items: list[dict[str, Any]] = []
    seen: set[tuple[str, Any]] = set()
    for card in raw:
        if not isinstance(card, dict):
            continue
        item = _feed_item(card)
        if (item["kind"], item["id"]) not in seen:
            seen.add((item["kind"], item["id"]))
            items.append(item)
    return _ok({"tab": tab.value, **_page(items, index=index, size=size, has_more=bool(raw))})


# --- heroes ------------------------------------------------------------------------------------------------------

def fetch_heroes(*, index: int, lang: LoreLanguageEnum) -> dict[str, Any]:
    """The hero list, 15 a page, newest first. Our pages count from 1, the lore site's from 0."""
    form = {"page": index - 1, "index_page": HERO_PAGE_SIZE, "lang": lore_lang(lang)}
    raw = _data(_call("/hero/getHeroList", form), missing="The lore hero list") or []
    items = []
    for hero in raw:
        if not isinstance(hero, dict):
            continue
        slug = str(hero.get("url_name") or "")
        items.append({
            "id": _int(hero.get("id")),
            "slug": slug,
            "name": _text(hero.get("name")),
            "title": _text(hero.get("title")),
            "image": image(hero.get("hero_cast_image")),
            "detail": _hero_path(slug),
        })
    return _ok(_page(items, index=index, size=HERO_PAGE_SIZE))


def _page_data(data: dict[str, Any]) -> dict[str, Any]:
    page = _decode(data.get("pageData"))
    return page if isinstance(page, dict) else {}


def _hero_chapters(slide: Any) -> list[dict[str, Any]]:
    """Extra chapters: the lore site sends parallel lists of titles and texts."""
    if not isinstance(slide, dict):
        return []
    titles = slide.get("title") or []
    bodies = slide.get("data") or []
    texts = slide.get("desc") or []
    chapters = []
    for position in range(max(len(titles), len(bodies), len(texts))):
        body = bodies[position] if position < len(bodies) else None
        blocks = content_blocks(body) if body else []
        if not blocks and position < len(texts) and isinstance(texts[position], str):
            blocks = text_blocks(texts[position])
        chapters.append({"title": _text(titles[position]) if position < len(titles) else None, "content": blocks})
    return chapters


def _story_images(info: Any) -> dict[str, Any]:
    info = _decode(info) or {}
    return {
        "background_landscape": image(info.get("background_land")),
        "background_portrait": image(info.get("background_port")),
        "share_landscape": image(info.get("share_land")),
        "share_portrait": image(info.get("share_port")),
    }


def fetch_hero_story(slug: str, lang: LoreLanguageEnum) -> dict[str, Any]:
    """A hero's story page: biography, chapters, role, relations and regions."""
    form = {"name": slug, "type": "story", "lang": lore_lang(lang), "is_preview": 0, "sort": ""}
    data = _data(_call("/getData", form), missing=f"Hero {slug!r}")
    if not isinstance(data, dict) or not data:
        raise _not_found(f"Hero {slug!r}")
    page = _page_data(data)
    hero = page.get("hero") or {}
    role = page.get("role") or {}
    url_name = str(data.get("url_name") or hero.get("url_name") or slug)
    relate = page.get("relate") or {}
    areas = page.get("area") or {}
    return _ok({
        "hero_id": _int(data.get("heroId")),
        "slug": url_name,
        "name": _text(hero.get("name")),
        "title": _text(hero.get("title")),
        "quote": _text(hero.get("voiceText")),
        "voice": media(hero.get("audio")),
        "content": content_blocks(hero.get("content")) or content_blocks([{"type": "text", "content": hero.get("desc")}]),
        "chapters": _hero_chapters(page.get("slide")),
        "role": {"name": _text(role.get("type")), "image": image(role.get("img"))} if role else None,
        "relations": [
            {
                "slug": str(item.get("url_name") or item.get("link") or ""),
                "relation": _text(item.get("relation")),
                "image": image(item.get("img")),
                "available": item.get("is_online") in (1, "1", True),
                "detail": _hero_path(str(item.get("url_name") or item.get("link") or "")),
            }
            for item in (relate.get("data") if isinstance(relate, dict) else relate) or []
            if isinstance(item, dict)
        ],
        "regions": [
            {
                "slug": str(item.get("url_name") or item.get("link") or ""),
                "name": _text(item.get("name") or item.get("title")),
                "image": image(item.get("img")),
                "detail": _region_path(str(item.get("url_name") or item.get("link") or "")),
            }
            for item in (areas.get("data") if isinstance(areas, dict) else areas) or []
            if isinstance(item, dict)
        ],
        "images": _story_images(data.get("info")),
        "url": f"{SITE_URL}/hero/{url_name}",
    })


def slug_from_url(url: Any) -> str | None:
    """The lore slug at the end of a hero's lore address (`.../lore/hero/LuoYi`), as the hero data gives it."""
    if not isinstance(url, str) or "/lore/hero/" not in url:
        return None
    slug = url.split("/lore/hero/", 1)[1].split("?", 1)[0].strip("/")
    return slug or None


def fetch_story_for_hero(hero_detail: Any, hero_identifier: str, lang: LoreLanguageEnum) -> dict[str, Any]:
    """The story of the hero a `/api/heroes/{hero}` answer describes, found through its lore address."""
    records = (hero_detail.get("data") or {}).get("records") if isinstance(hero_detail, dict) else None
    url = ((records or [{}])[0].get("data") or {}).get("url") if records else None
    slug = slug_from_url(url)
    if slug is None:
        raise _not_found(f"A story for hero {hero_identifier!r}")
    return fetch_hero_story(slug, lang)


# --- regions -----------------------------------------------------------------------------------------------------

def fetch_regions(*, size: int, index: int, lang: LoreLanguageEnum) -> dict[str, Any]:
    form = {"page": index, "page_size": size, "lang": lore_lang(lang)}
    raw = _data(_call("/area/list", form), missing="The lore regions") or []
    items = []
    for area in raw:
        if not isinstance(area, dict):
            continue
        slug = str(area.get("url_name") or "")
        items.append({
            "id": _int(area.get("id")),
            "slug": slug,
            "name": _text(area.get("name")),
            "image": image(area.get("thumb")),
            "name_image": image(area.get("area_name_pic")),
            "banner": image(area.get("big_image")),
            "detail": _region_path(slug),
        })
    return _ok(_page(items, index=index, size=size))


def _region_sections(story: Any) -> list[dict[str, Any]]:
    """A region's chapters; each has pages given as parallel lists (images, subtitles, texts)."""
    story = _decode(story) or {}
    sections = []
    for module in story.get("area_module") or []:
        if not isinstance(module, dict):
            continue
        images = module.get("img") or []
        large = module.get("big_image") or []
        subtitles = module.get("subtitle") or []
        bodies = module.get("data") or []
        texts = module.get("desc") or []
        pages = []
        for position in range(max(len(images), len(bodies), len(texts))):
            body = bodies[position] if position < len(bodies) else None
            blocks = content_blocks(body) if body else []
            if not blocks and position < len(texts) and isinstance(texts[position], str):
                blocks = text_blocks(texts[position])
            pages.append({
                "subtitle": _text(subtitles[position]) if position < len(subtitles) else None,
                "image": image(images[position]) if position < len(images) else None,
                "image_large": image(large[position]) if position < len(large) else None,
                "content": blocks,
            })
        sections.append({"title": _text(module.get("title")), "icon": image(module.get("icon")), "pages": pages})
    return sections


def fetch_region(slug: str, lang: LoreLanguageEnum) -> dict[str, Any]:
    form = {"name": slug, "type": "area", "lang": lore_lang(lang), "is_preview": 0, "sort": ""}
    data = _data(_call("/getData", form), missing=f"Region {slug!r}")
    if not isinstance(data, dict) or not data:
        raise _not_found(f"Region {slug!r}")
    page = _page_data(data)
    home = page.get("home") or {}
    heroes = page.get("heros") or {}
    info = _decode(data.get("info")) or {}
    url_name = str(data.get("url_name") or slug)
    return _ok({
        "id": _int(data.get("areaId")),
        "slug": url_name,
        "name": _text(home.get("plate_name")) or _text(data.get("area")),
        "name_image": image(home.get("area_name_pic")),
        "image": image(home.get("img")),
        "content": content_blocks(home.get("content")) or content_blocks([{"type": "text", "content": home.get("title")}]),
        "heroes_title": _text(heroes.get("title")),
        "heroes": [
            {
                "slug": str(item.get("url_name") or item.get("link") or ""),
                "image": image(item.get("img")),
                "detail": _hero_path(str(item.get("url_name") or item.get("link") or "")),
            }
            for item in heroes.get("data") or []
            if isinstance(item, dict)
        ],
        "sections": _region_sections(data.get("storyContent")),
        "images": {
            "background_landscape": image(info.get("background_land")),
            "background_portrait": image(info.get("background_port")),
            "share_landscape": image(info.get("share_land")),
            "share_portrait": image(info.get("share_port")),
        },
        "url": f"{SITE_URL}/area/{url_name}",
    })


# --- collections -------------------------------------------------------------------------------------------------

def fetch_collections(
    tab: LoreCollectionTabEnum, sort: LoreSortEnum, *, size: int, index: int, lang: LoreLanguageEnum
) -> dict[str, Any]:
    form = {"type": COLLECTION_TABS[tab], "sort": COLLECTION_SORTS[sort], "page": index, "page_size": size, "lang": lore_lang(lang)}
    raw = _data(_call("/album/list", form), missing="The lore collections") or []
    items = []
    for album in raw:
        if not isinstance(album, dict):
            continue
        items.append({
            "id": _int(album.get("id")),
            "type": COLLECTION_TYPES.get(_int(album.get("type")) or 0),
            "title": _text(album.get("title")),
            "subtitle": _text(album.get("hero_name")),
            "image": image(album.get("thumb")),
            "detail": _collection_path(album.get("id")),
        })
    return _ok({"tab": tab.value, "sort": sort.value, **_page(items, index=index, size=size)})


def fetch_likes(item_id: int, kind: int) -> int | None:
    """How many players liked an item; None when the lore site does not say."""
    try:
        data = _data(_call("/praise/getPraise", {"id": item_id, "type": kind}), missing="Likes")
    except AppError:
        return None
    return _int(data.get("count")) if isinstance(data, dict) else None


def fetch_collection(collection_id: int, lang: LoreLanguageEnum) -> dict[str, Any]:
    """One collection: a side story's text, a teaser's video or a comic's pages, with the heroes it features."""
    data = _data(_call("/album/detail", {"id": collection_id, "lang": lore_lang(lang)}), missing=f"Collection {collection_id}")
    # A missing collection answers `code: 0` with an empty list.
    if not isinstance(data, dict) or not data:
        raise _not_found(f"Collection {collection_id}")
    kind = COLLECTION_TYPES.get(_int(data.get("type")) or 0)
    video_url = _url(data.get("video_link"))
    next_id = _int(data.get("next_album_id"))
    return _ok({
        "id": _int(data.get("id")) or collection_id,
        "type": kind,
        "title": _text(data.get("title")),
        "subtitle": _text(data.get("hero_name")),
        "image": image(data.get("thumb")),
        "content": content_blocks(data.get("story_content")),
        "video": {"description": _text(data.get("video_desc")), "url": video_url} if video_url else None,
        "pages": [url for url in (image(page) for page in _decode(data.get("comic_content")) or []) if url],
        "heroes": [
            {
                "id": _int(hero.get("id")),
                "slug": str(hero.get("url_name") or ""),
                "name": _text(hero.get("name")),
                "title": _text(hero.get("nickname")),
                "image": image(hero.get("img")),
                "detail": _hero_path(str(hero.get("url_name") or "")),
            }
            for hero in _decode(data.get("relation_hero")) or []
            if isinstance(hero, dict)
        ],
        "related": [
            {
                "id": _int(item.get("id")),
                "title": _text(item.get("title")),
                "image": image(item.get("thumb") or item.get("img")),
                "detail": _collection_path(item.get("id")),
            }
            for item in _decode(data.get("relation_content")) or []
            if isinstance(item, dict)
        ],
        "next": {"id": next_id, "detail": _collection_path(next_id)} if next_id else None,
        "likes": fetch_likes(collection_id, _LIKE_KIND_COLLECTION),
        "url": f"{SITE_URL}/albumitem/{_int(data.get('id')) or collection_id}/{_int(data.get('type')) or 1}/{lore_lang(lang)}",
    })


# --- metaverse ---------------------------------------------------------------------------------------------------

def _metaverse_character(raw: dict[str, Any]) -> dict[str, Any]:
    video = _url(raw.get("video_url"))
    return {
        "id": _int(raw.get("id")),
        "name": _text(raw.get("name")),
        # Villains have a title and a biography; the heroes' `desc` is a placeholder ("hero1 desc"), left out.
        "title": _text(raw.get("title")),
        "biography": _text(raw.get("blog")),
        "avatar": image(raw.get("hero_avatar")),
        "image": image(raw.get("hero_img")),
        "height": _text(raw.get("height")),
        "age": _text(raw.get("age")),
        "hobbies": _text(raw.get("hobby")),
        "personality": _text(raw.get("character")),
        "ability": _text(raw.get("ability")),
        "position": _text(raw.get("position")),
        "video": {"url": video, "image": image(raw.get("video_img"))} if video else None,
        "comic_covers": [url for url in (image(item.get("cover_picture")) for item in raw.get("cartoon") or [] if isinstance(item, dict)) if url],
    }


def fetch_metaverse(lang: LoreLanguageEnum) -> dict[str, Any]:
    """The Sephirah Universe page: its world, superheroes, villains, artwork, fan comics and animations."""
    data = _data(_call("/superHero/base", {"lang": lore_lang(lang)}, method="GET"), missing="The metaverse")
    if not isinstance(data, dict) or not data:
        raise _not_found("The metaverse")
    share = (_decode(data.get("share")) or [{}])[0] or {}
    return _ok({
        "title": _text(share.get("share_title")),
        "description": _text(share.get("share_desc")),
        "image": image(share.get("share_img")),
        "world": _text(data.get("world_outlook")),
        "heroes": [_metaverse_character(raw) for raw in data.get("super_hero") or [] if isinstance(raw, dict)],
        "villains": [_metaverse_character(raw) for raw in data.get("super_villain") or [] if isinstance(raw, dict)],
        "artwork": [{"id": _int(raw.get("id")), "image": image(raw.get("img"))} for raw in data.get("original_painting") or [] if isinstance(raw, dict)],
        "fan_comics": [
            {"id": _int(raw.get("id")), "image": image(raw.get("img")), "author": _text(raw.get("author"))}
            for raw in data.get("doujin_comic") or []
            if isinstance(raw, dict)
        ],
        "animations": [
            {
                "title": _text(raw.get("title")),
                "image": image(raw.get("cover_picture")),
                "collection_id": _int(raw.get("url")),
                "detail": _collection_path(raw.get("url")) if _int(raw.get("url")) else None,
            }
            for raw in data.get("cartoon") or []
            if isinstance(raw, dict)
        ],
        "url": f"{SITE_URL}/superHero",
    })


# --- themed event pages ------------------------------------------------------------------------------------------

_EVENT_ROUTES = {LoreEventEnum.FORSAKEN_LIGHT: "ForsakenLight", LoreEventEnum.NECROKEEP: "NecroKeep"}
_EVENT_KEYS = {LoreEventEnum.FORSAKEN_LIGHT: "hero_ac_001", LoreEventEnum.NECROKEEP: "necroKeep_ac_002"}


def _share(raw: Any) -> dict[str, Any]:
    share = (_decode(raw) or [{}])[0] or {}
    return {
        "title": _text(share.get("share_title")),
        "description": _text(share.get("share_desc")),
        "image": image(share.get("share_img")),
        "popup": _text(share.get("pop_text")),
    }


def _forsaken_light(block: dict[str, Any]) -> dict[str, Any]:
    heroes = []
    for raw in block.get("data") or []:
        if not isinstance(raw, dict):
            continue
        comic_id = _int(raw.get("comics_id"))
        video = _url(raw.get("cg_link"))
        heroes.append({
            "name": _text(raw.get("name")),
            "title": _text(raw.get("desc")),
            "race": _text(raw.get("race")),
            "birthplace": _text(raw.get("birthplace")),
            "birthday": _text(raw.get("birthday")),
            "likes": _text(raw.get("likes")),
            "image": image(raw.get("hero_img")),
            "banner": image(raw.get("hero_banner")),
            "story": {
                "title": _text(raw.get("story_title")),
                "content": content_blocks([{"type": "text", "content": raw.get("story_content")}]),
                "image": image(raw.get("story_pic")),
            },
            "comic": {"collection_id": comic_id, "image": image(raw.get("comics_img")), "detail": _collection_path(comic_id)} if comic_id else None,
            "video": {"url": video, "image": image(raw.get("cg_img"))} if video else None,
        })
    return {"heroes": heroes}


def _entries(raw: Any) -> list[dict[str, Any]]:
    return [
        {
            "name": _text(item.get("name")),
            "content": content_blocks([{"type": "text", "content": item.get("introduction")}]),
            "images": [
                {"image": image(picture.get("img")), "image_large": image(picture.get("img_big"))}
                for picture in item.get("imgData") or []
                if isinstance(picture, dict)
            ],
        }
        for item in raw or []
        if isinstance(item, dict)
    ]


def _necrokeep(block: dict[str, Any]) -> dict[str, Any]:
    book = block.get("book") or {}
    video = block.get("video") or {}
    return {
        "ended_at": _text(block.get("end_time")),
        "music": media(block.get("music")),
        "poem": _text(block.get("comic_poem")),
        "characters": [
            {
                "name": _text(raw.get("name")),
                "title": _text(raw.get("title")),
                "race": _text(raw.get("race")),
                "birthplace": _text(raw.get("birthplace")),
                "birthday": _text(raw.get("birthday")),
                "likes": _text(raw.get("likes")),
                "voice": media(raw.get("audio")),
                "introduction": _text(raw.get("introduction")),
                "story": {"title": _text(raw.get("story_name")), "content": content_blocks(raw.get("story"))},
            }
            for raw in block.get("archive") or []
            if isinstance(raw, dict)
        ],
        "places": _entries(book.get("scene")),
        "creatures": _entries(book.get("creatures")),
        "song": {"title": _text(book.get("song_name")), "lyrics": _text(book.get("song"))},
        "comics": [
            {
                "name": _text(raw.get("name")),
                "image": image(raw.get("poster")),
                "collection_id": _int(raw.get("comic_id")),
                "detail": _collection_path(raw.get("comic_id")) if _int(raw.get("comic_id")) else None,
            }
            for raw in video.get("comic") or []
            if isinstance(raw, dict)
        ],
        "videos": [
            {"name": _text(raw.get("name")), "image": image(raw.get("poster")), "url": _url(raw.get("video_url"))}
            for raw in video.get("cg") or []
            if isinstance(raw, dict)
        ],
    }


def fetch_event(event: LoreEventEnum, lang: LoreLanguageEnum) -> dict[str, Any]:
    """A themed event page (Forsaken Light, Necrokeep); both are kept in the home page's settings."""
    block = _decode(_config(lang).get(_EVENT_KEYS[event]))
    if not isinstance(block, dict) or not block:
        raise _not_found(f"Event {event.value!r}")
    body = _forsaken_light(block) if event is LoreEventEnum.FORSAKEN_LIGHT else _necrokeep(block)
    return _ok({"event": event.value, "share": _share(block.get("share")), **body, "url": f"{SITE_URL}/{_EVENT_ROUTES[event]}"})
