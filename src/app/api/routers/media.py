from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path, Query

from app.api.dependencies import require_api_available
from app.api.params import Lang, PageIndex, PageSize
from app.core.enums import (
    FanArtChannelEnum,
    FanArtSortEnum,
    LanguageEnum,
    NewsSortEnum,
    VideoChannelEnum,
)
from app.schemas.news import NewsCollectionResponse
from app.services.media import (
    fetch_banners,
    fetch_fan_art,
    fetch_fan_art_post,
    fetch_video,
    fetch_videos,
)
from app.services.news import SEARCH_MAX_LENGTH
from app.utils.client_ip import bind_client_ip

router = APIRouter(
    prefix="/api/media",
    tags=["media"],
    dependencies=[
        Depends(require_api_available),
        Depends(bind_client_ip)
    ]
)

_IMAGE = "https://akmweb.youngjoygame.com/web/gms/image/"
_PICTURE = "https://akmwebstatic.yuanzhanapp.com/web/madmin/"
_VIDEO_COVER = _IMAGE + "c93951dfce3e586452f1a17d5e888f47.jpg"
_VIDEO_TAGS = [
    {"_object": 2677469, "id": 2693968, "parent": {"_object": 2677469, "id": 2692461, "title": "tag"}, "title": "Sneak Peek"},
]
_VIDEO_TITLE = "Another Side of Courage | New Hero Dori Design Concept Video | MLBB"
_AUTHOR = {"_object": 2667535, "avatar": _IMAGE + "fc4c90896123dee44d420c7dcef67482.png", "id": 2679124, "name": "Mobile Legends: Bang Bang"}
_FAN_ART = {
    "data": {
        "author": {"_object": 2667535, "avatar": _PICTURE + "image_ed5c8c4c137aaa51060b0e5a7352055c.png", "id": 2679127, "name": "MGL"},
        "cover": _IMAGE + "40d38c4c3762a067acdd79cf0b43a27e.jpg",
        "images": [{"url": _PICTURE + "image_3b6e638866fbd5f8be2433244f596d76", "width": 2440, "height": 2440}],
        "title": "It's raining.\n\nMGL Artist: yo_kapz",
    },
    "dynamic": {"views": 13823},
    "id": 2693586,
}


def _ok(records: list[dict[str, Any]], total: int) -> dict[str, Any]:
    return {
        200: {
            "description": "Successful Response",
            "content": {"application/json": {"example": {"code": 0, "message": "OK", "data": {"records": records, "total": total}}}},
        }
    }


def _not_found(code: str, message: str) -> dict[int, Any]:
    return {
        404: {
            "description": message,
            "content": {
                "application/json": {
                    "example": {"status": "error", "code": code, "message": message, "timestamp": "2026-12-18T00:00:00Z"}
                }
            },
        }
    }


_SEARCH = Query(
    title="Search",
    description="Text to find in the title, case-insensitive. Matched as plain text.",
    min_length=1,
    max_length=SEARCH_MAX_LENGTH,
)


@router.get(
    path="/videos",
    name="api.media.videos",
    response_model=NewsCollectionResponse,
    summary="Videos",
    description=(
        "Retrieve the official site's videos (trailers, hero spotlights, patch previews and skin showcases), one channel "
        "at a time, newest first by default. Supports search, a hero filter, a tag filter, sorting, pagination and "
        "localization.\n\n"
        "Query parameters:\n"
        "- **channel**: Video channel. Allowed values: `for-you` (default, every video), `hot`, `heroes` (hero trailers "
        "and spotlights), `patch`, `skins`.\n"
        "- **search**: Text to find in the title, case-insensitive (e.g., `trailer`). Matched as plain text.\n"
        "- **hero**: Only videos about this hero, by ID or name (e.g., `134` or `dori`).\n"
        "- **tag**: Only videos with this tag ID, taken from a video's `tag` list (e.g., `2693968` for Sneak Peek).\n"
        "- **sort**: `latest` (default, pinned videos first, then newest), `popular` (most viewed) or `oldest`.\n"
        "- **size**: Number of items per page (minimum: 1).\n"
        "- **index**: Page index (starting from 1).\n"
        "- **lang**: Language code for localized content (default: `en`). Only videos with a title in that language "
        "are listed, so totals differ between languages.\n\n"
        "The response includes video data:\n"
        "- **records**: Array of videos, each containing:\n"
        "    - **id**: Video ID, used by `/api/media/videos/{video_id}`.\n"
        "    - **data.title**: Video title.\n"
        "    - **data.cover**: Cover image URL.\n"
        "    - **data.start_time**: Publication time (Unix milliseconds).\n"
        "    - **data.channel**: Channels the video appears in, each as `key` (the value the `channel` filter takes) and `title`.\n"
        "    - **data.tag**: Tags of the video (ID and name).\n"
        "    - **dynamic.views**: View count.\n"
        "- **total**: Number of videos that match.\n\n"
        "This endpoint is useful for:\n"
        "- Showing a new hero's trailers on its page.\n"
        "- Listing the latest patch and skin videos in an app or bot."
    ),
    responses=_ok(
        [
            {
                "data": {"cover": _VIDEO_COVER, "kind": "video", "start_time": 1796889600000, "tag": _VIDEO_TAGS, "title": _VIDEO_TITLE},
                "dynamic": {"views": 4695},
                "id": 3774724,
            }
        ],
        226,
    ),
)
def media_videos(
    channel: Annotated[
        VideoChannelEnum,
        Query(title="Channel", description="Video channel to list."),
    ] = VideoChannelEnum.FOR_YOU,
    search: Annotated[str | None, _SEARCH] = None,
    hero: Annotated[
        str | None,
        Query(title="Hero", description="Only videos about this hero, by ID or name.", min_length=1, max_length=50),
    ] = None,
    tag: Annotated[
        int | None,
        Query(title="Tag ID", description="Only videos with this tag ID, from a video's `tag` list.", ge=1),
    ] = None,
    sort: Annotated[
        NewsSortEnum,
        Query(title="Sort", description="`latest`, `popular` (most viewed) or `oldest`."),
    ] = NewsSortEnum.LATEST,
    size: PageSize = 20,
    index: PageIndex = 1,
    lang: Lang = LanguageEnum.ENGLISH
) -> object:
    return fetch_videos(channel, search=search, hero=hero, tag=tag, sort=sort, size=size, index=index, lang=lang.value)


@router.get(
    path="/videos/{video_id}",
    name="api.media.video",
    response_model=NewsCollectionResponse,
    summary="Video",
    description=(
        "Retrieve one video from the official site with its YouTube ID, description and featured heroes. "
        "Supports query parameter for localization.\n\n"
        "Path parameters:\n"
        "- **video_id**: Video ID from the video list (`/api/media/videos`).\n\n"
        "Query parameters:\n"
        "- **lang**: Language code for localized content (default: `en`).\n\n"
        "The response includes the video as the only entry of **records**, with the list fields plus:\n"
        "- **data.video**: YouTube video ID (watch at `https://www.youtube.com/watch?v=<id>`).\n"
        "- **data.brief**: Short summary.\n"
        "- **data.body**: Description as HTML.\n"
        "- **data.author**: Author name and avatar.\n"
        "- **data.hero**: Heroes the video is about (with `hero_id`, usable with `/api/heroes/{hero_identifier}`), when it names any.\n\n"
        "An ID that is not a video of the video page answers 404 `VIDEO_NOT_FOUND`.\n\n"
        "This endpoint is useful for:\n"
        "- Embedding an official trailer in an app or a page."
    ),
    responses={
        **_ok(
            [
                {
                    "data": {
                        "author": _AUTHOR,
                        "body": "<div class=\"mt-rich-text-root\"><div>Another Side of Courage ...</div></div>",
                        "brief": _VIDEO_TITLE,
                        "cover": _VIDEO_COVER,
                        "hero": [{"hero_id": 134, "id": 3771457, "head": _IMAGE + "0a1667c684bba5429766cdd9c7e537cb.jpg"}],
                        "kind": "video",
                        "start_time": 1796889600000,
                        "tag": _VIDEO_TAGS,
                        "title": _VIDEO_TITLE,
                        "video": "ognwuia35ck",
                    },
                    "dynamic": {"views": 4695},
                    "id": 3774724,
                }
            ],
            1,
        ),
        **_not_found("VIDEO_NOT_FOUND", "No video with id 1 on the official video page."),
    },
)
def media_video(
    video_id: Annotated[int, Path(title="Video ID", description="Video ID from the video list.", ge=1)],
    lang: Lang = LanguageEnum.ENGLISH
) -> object:
    return fetch_video(video_id, lang.value)


_FAN_ART_SHAPE = (
    "    - **id**: Post ID, used by `/api/media/fan-art/{post_id}`.\n"
    "    - **data.title**: Post title, with the artist's credit (e.g., `MGL Artist: @name`). Show it with the picture.\n"
    "    - **data.images**: The pictures, each with **url**, **width** and **height** (in pixels, when the site gives them).\n"
    "    - **data.cover**: Thumbnail URL.\n"
    "    - **data.author**: Account that posted it, with its avatar.\n"
    "    - **data.channel**: Channels the post appears in, each as `key` (the value the `channel` filter takes) and `title`.\n"
    "    - **dynamic.views**: View count.\n"
)


@router.get(
    path="/fan-art",
    name="api.media.fan_art",
    response_model=NewsCollectionResponse,
    summary="Fan art",
    description=(
        "Retrieve the player-made art shown on the official site (illustrations, hero and skin designs, comics), "
        "one channel at a time. Supports search, sorting, pagination and localization.\n\n"
        "Query parameters:\n"
        "- **channel**: Fan art channel. Allowed values: `new` (default), `illustration`, `design`, `comics`, `fun-corner`.\n"
        "- **search**: Text to find in the title, case-insensitive (e.g., `layla`). Matched as plain text.\n"
        "- **sort**: `latest` (default, the site's own order) or `popular` (most viewed). Posts carry no date.\n"
        "- **size**: Number of items per page (minimum: 1).\n"
        "- **index**: Page index (starting from 1).\n"
        "- **lang**: Language code for localized content (default: `en`).\n\n"
        "The response includes fan art data:\n"
        "- **records**: Array of posts, each containing:\n"
        + _FAN_ART_SHAPE
        + "- **total**: Number of posts that match.\n\n"
        "The art belongs to the players who made it: keep the credit in the title next to it.\n\n"
        "This endpoint is useful for:\n"
        "- A fan art gallery in a community app or site."
    ),
    responses=_ok([_FAN_ART], 29),
)
def media_fan_art(
    channel: Annotated[
        FanArtChannelEnum,
        Query(title="Channel", description="Fan art channel to list."),
    ] = FanArtChannelEnum.NEW,
    search: Annotated[str | None, _SEARCH] = None,
    sort: Annotated[
        FanArtSortEnum,
        Query(title="Sort", description="`latest` (the site's order) or `popular` (most viewed)."),
    ] = FanArtSortEnum.LATEST,
    size: PageSize = 20,
    index: PageIndex = 1,
    lang: Lang = LanguageEnum.ENGLISH
) -> object:
    return fetch_fan_art(channel, search=search, sort=sort, size=size, index=index, lang=lang.value)


@router.get(
    path="/fan-art/{post_id}",
    name="api.media.fan_art_post",
    response_model=NewsCollectionResponse,
    summary="Fan art post",
    description=(
        "Retrieve one fan art post from the official site. Supports query parameter for localization.\n\n"
        "Path parameters:\n"
        "- **post_id**: Post ID from the fan art list (`/api/media/fan-art`).\n\n"
        "Query parameters:\n"
        "- **lang**: Language code for localized content (default: `en`).\n\n"
        "The response includes the post as the only entry of **records**:\n"
        + _FAN_ART_SHAPE
        + "\nAn ID that is not a post of the fan art page answers 404 `FAN_ART_NOT_FOUND`."
    ),
    responses={
        **_ok([_FAN_ART], 1),
        **_not_found("FAN_ART_NOT_FOUND", "No fan art post with id 1 on the official fan art page."),
    },
)
def media_fan_art_post(
    post_id: Annotated[int, Path(title="Post ID", description="Post ID from the fan art list.", ge=1)],
    lang: Lang = LanguageEnum.ENGLISH
) -> object:
    return fetch_fan_art_post(post_id, lang.value)


@router.get(
    path="/banners",
    name="api.media.banners",
    response_model=NewsCollectionResponse,
    summary="Home page banners",
    description=(
        "Retrieve the banners in the official site's home page carousel: the newest heroes, events and videos, "
        "in the site's order. Supports query parameter for localization.\n\n"
        "Query parameters:\n"
        "- **lang**: Language code for localized content (default: `en`). Each language has its own pictures.\n\n"
        "The response includes banner data:\n"
        "- **records**: Array of banners, each containing:\n"
        "    - **id**: Banner ID.\n"
        "    - **data.picture**: Banner image URL.\n"
        "    - **data.url**: Page the banner opens on the official site.\n"
        "    - **data.link**: `internal` (a page of the official site) or `external`.\n"
        "    - **data.start_time**: When the banner went up (Unix milliseconds).\n"
        "    - **data.target**: The post it opens as `type` (`video` or `news`), `id` and the API `path` that answers "
        "it (e.g., `/api/media/videos/3774724`), or null for any other page.\n"
        "- **total**: Number of banners.\n\n"
        "This endpoint is useful for:\n"
        "- Showing what the game is promoting right now."
    ),
    responses=_ok(
        [
            {
                "data": {
                    "link": "internal",
                    "picture": _IMAGE + "8f7669f58ea0ad3a3a5c885630c15120.jpg",
                    "sort": 100,
                    "start_time": 1796889600000,
                    "target": {"type": "video", "id": 3774724, "path": "/api/media/videos/3774724"},
                    "url": "https://www.mobilelegends.com/video/detail?videoid=3774724",
                },
                "id": 3774725,
            }
        ],
        6,
    ),
)
def media_banners(lang: Lang = LanguageEnum.ENGLISH) -> object:
    return fetch_banners(lang.value)
