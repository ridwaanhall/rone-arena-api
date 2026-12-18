from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Request
from fastapi.responses import Response

from app.api.dependencies import require_api_available
from app.core.enums import (
    FanArtChannelEnum,
    FeedEnum,
    LanguageEnum,
    NewsChannelEnum,
    VideoChannelEnum,
)
from app.core.exceptions import AppError
from app.utils.client_ip import bind_client_ip

router = APIRouter(
    prefix="/api/feeds",
    tags=["addon"],
    dependencies=[Depends(require_api_available), Depends(bind_client_ip)],
)

_CHANNELS: dict[FeedEnum, type] = {
    FeedEnum.NEWS: NewsChannelEnum,
    FeedEnum.VIDEOS: VideoChannelEnum,
    FeedEnum.FAN_ART: FanArtChannelEnum,
}
_MEDIA_TYPES = {"rss": "application/rss+xml; charset=utf-8", "atom": "application/atom+xml; charset=utf-8"}

_DESCRIPTION = (
    "Follow the game's news, videos, fan art, lore or patch notes in a feed reader, a Discord bot or any app that "
    "reads {name}. The feed lists the newest items of the matching endpoint.\n\n"
    "Path parameters:\n"
    "- **feed**: `news`, `videos`, `fan-art`, `lore` or `patches`.\n\n"
    "Query parameters:\n"
    "- **channel**: For `news` (`for-you`, `patch`, `events`, `esports`, `bulletin`), `videos` (`for-you`, `hot`, "
    "`heroes`, `patch`, `skins`) and `fan-art` (`new`, `illustration`, `design`, `comics`, `fun-corner`).\n"
    "- **hero**: For `videos`: only videos about this hero (ID or name).\n"
    "- **size**: Items in the feed (1 to 50, default 20).\n"
    "- **lang**: Language code for localized content (default: `en`; lore is written in `en`, `id`, `ms`, `pt` "
    "and `es`, and shows other languages in English).\n\n"
    "Each item links to the page that shows it on Arena Academy, the community site built on this API, and its id "
    "is the item's address in this API. Fan art and lore items have no date in the source. Credit fan art to the "
    "artist named in its title.\n\n"
    "This endpoint is useful for:\n"
    "- Posting new patch notes or videos to a chat channel as they come out."
)


def _feed(request: Request, feed: FeedEnum, fmt: str, channel: str | None, hero: str | None, size: int, lang: LanguageEnum) -> Response:
    from app.services.feeds import feed_items, feed_link, render_atom, render_rss

    allowed = _CHANNELS.get(feed)
    if channel is not None and (allowed is None or channel not in {member.value for member in allowed}):
        choices = ", ".join(f"`{member.value}`" for member in allowed) if allowed else "none"
        raise AppError(status_code=422, code="VALIDATION_ERROR", message=f"Unknown channel '{channel}' for the {feed.value} feed. Channels: {choices}.")
    if hero is not None and feed is not FeedEnum.VIDEOS:
        raise AppError(status_code=422, code="VALIDATION_ERROR", message="Only the videos feed takes a hero.")
    items = feed_items(feed.value, channel=channel, hero=hero, lang=lang.value, size=size)
    render = render_rss if fmt == "rss" else render_atom
    body = render(feed.value, items, self_url=str(request.url), link=feed_link(feed.value, channel), lang=lang.value)
    return Response(content=body, media_type=_MEDIA_TYPES[fmt])


FeedParam = Annotated[FeedEnum, Path(title="Feed", description="`news`, `videos`, `fan-art`, `lore` or `patches`.")]
ChannelParam = Annotated[str | None, Query(title="Channel", description="A channel of the news, videos or fan art feed.", max_length=20)]
HeroParam = Annotated[str | None, Query(title="Hero", description="Videos feed only: videos about this hero (ID or name).", min_length=1, max_length=40)]
SizeParam = Annotated[int, Query(title="Size", description="Items in the feed.", ge=1, le=50)]
LangParam = Annotated[LanguageEnum, Query(title="Language", description="Language code for localized content.")]


def _responses(media_type: str, example: str) -> dict[int | str, dict[str, object]]:
    return {200: {"description": "The feed", "content": {media_type: {"example": example}}}}


_RSS_EXAMPLE = (
    '<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0"><channel><title>Patch notes | Rone Arena</title>'
    "<link>https://arena-academy.rone.dev/news</link><item><title>2.2.38 PATCH NOTES</title>"
    "<link>https://arena-academy.rone.dev/news/3774759</link>"
    '<guid isPermaLink="false">https://arena.rone.dev/api/patches/2.2.38</guid>'
    "<pubDate>Wed, 16 Dec 2026 00:00:00 +0000</pubDate></item></channel></rss>"
)
_ATOM_EXAMPLE = (
    '<?xml version="1.0" encoding="UTF-8"?>\n<feed xmlns="http://www.w3.org/2005/Atom"><title>Patch notes | Rone Arena</title>'
    '<entry><title>2.2.38 PATCH NOTES</title><link href="https://arena-academy.rone.dev/news/3774759"/>'
    "<id>https://arena.rone.dev/api/patches/2.2.38</id><updated>2026-12-16T00:00:00+00:00</updated></entry></feed>"
)


@router.get(
    path="/{feed}.rss",
    name="api.feeds.rss",
    summary="RSS feed",
    description=_DESCRIPTION.format(name="RSS 2.0"),
    response_class=Response,
    responses=_responses(_MEDIA_TYPES["rss"].split(";")[0], _RSS_EXAMPLE),
)
def rss_feed(request: Request, feed: FeedParam, channel: ChannelParam = None, hero: HeroParam = None, size: SizeParam = 20, lang: LangParam = LanguageEnum.ENGLISH) -> Response:
    return _feed(request, feed, "rss", channel, hero, size, lang)


@router.get(
    path="/{feed}.atom",
    name="api.feeds.atom",
    summary="Atom feed",
    description=_DESCRIPTION.format(name="Atom"),
    response_class=Response,
    responses=_responses(_MEDIA_TYPES["atom"].split(";")[0], _ATOM_EXAMPLE),
)
def atom_feed(request: Request, feed: FeedParam, channel: ChannelParam = None, hero: HeroParam = None, size: SizeParam = 20, lang: LangParam = LanguageEnum.ENGLISH) -> Response:
    return _feed(request, feed, "atom", channel, hero, size, lang)
