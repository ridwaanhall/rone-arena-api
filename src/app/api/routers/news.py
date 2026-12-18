from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query

from app.api.dependencies import require_api_available
from app.api.params import Lang, PageIndex, PageSize
from app.core.enums import LanguageEnum, NewsChannelEnum, NewsSortEnum
from app.schemas.news import NewsCollectionResponse
from app.services.news import SEARCH_MAX_LENGTH, fetch_news, fetch_news_detail
from app.utils.client_ip import bind_client_ip

router = APIRouter(
    prefix="/api/news",
    tags=["news"],
    dependencies=[
        Depends(require_api_available),
        Depends(bind_client_ip)
    ]
)

_EXAMPLE_TAGS = [
    {"id": 2694030, "parent": {"id": 2692461, "title": "tag"}, "title": "Patch"},
]
_EXAMPLE_COVER = "https://akmweb.youngjoygame.com/web/gms/image/f5f8e6c24c3dd560836df725b08cf05f.jpg"


@router.get(
    path="",
    name="api.news.list",
    response_model=NewsCollectionResponse,
    summary="News list",
    description=(
        "Retrieve posts from the game's official news page, one channel at a time, newest first by default. "
        "Supports search, a tag filter, sorting, pagination and localization.\n\n"
        "Query parameters:\n"
        "- **channel**: News channel. Allowed values: `for-you` (default, the mix shown first), `patch` (patch notes), "
        "`events`, `esports`, `bulletin` (announcements such as cheating punishments).\n"
        "- **search**: Text to find in the title, case-insensitive (e.g., `punishment`). Matched as plain text.\n"
        "- **tag**: Only posts with this tag ID, taken from a post's `tag` list (e.g., `2694030` for Patch).\n"
        "- **sort**: `latest` (default, pinned posts first, then newest), `popular` (most viewed) or `oldest`.\n"
        "- **size**: Number of items per page (minimum: 1).\n"
        "- **index**: Page index (starting from 1).\n"
        "- **lang**: Language code for localized content (default: `en`). Only posts with a title in that language "
        "are listed, so totals differ between languages.\n\n"
        "The response includes news data:\n"
        "- **records**: Array of posts, each containing:\n"
        "    - **id**: Post ID, used by `/api/news/{news_id}`.\n"
        "    - **data.title**: Post title.\n"
        "    - **data.kind**: `article` or `video`.\n"
        "    - **data.cover**: Cover image URL.\n"
        "    - **data.start_time**: Publication time (Unix milliseconds).\n"
        "    - **data.channel**: Channels the post appears in, each as `key` (the value the `channel` filter takes) and `title`.\n"
        "    - **data.tag**: Tags of the post (ID and name).\n"
        "    - **dynamic.views**: View count.\n"
        "- **total**: Number of posts that match.\n\n"
        "This endpoint is useful for:\n"
        "- Showing the latest patch notes, events and announcements in an app or bot.\n"
        "- Finding past posts by title.\n"
        "- Ranking the most read news."
    ),
    responses={
        200: {
            "description": "Successful Response",
            "content": {
                "application/json": {
                    "example": {
                        "code": 0,
                        "message": "OK",
                        "data": {
                            "records": [
                                {
                                    "data": {
                                        "cover": _EXAMPLE_COVER,
                                        "kind": "article",
                                        "start_time": 1797408000000,
                                        "tag": _EXAMPLE_TAGS,
                                        "title": "2.2.38 PATCH NOTES",
                                    },
                                    "dynamic": {"views": 9444},
                                    "id": 3774759,
                                }
                            ],
                            "total": 74,
                        },
                    }
                }
            },
        }
    },
)
def news_list(
    channel: Annotated[
        NewsChannelEnum,
        Query(title="Channel", description="News channel to list."),
    ] = NewsChannelEnum.FOR_YOU,
    search: Annotated[
        str | None,
        Query(
            title="Search",
            description="Text to find in the title, case-insensitive. Matched as plain text.",
            min_length=1,
            max_length=SEARCH_MAX_LENGTH,
        ),
    ] = None,
    tag: Annotated[
        int | None,
        Query(title="Tag ID", description="Only posts with this tag ID, from a post's `tag` list.", ge=1),
    ] = None,
    sort: Annotated[
        NewsSortEnum,
        Query(title="Sort", description="`latest`, `popular` (most viewed) or `oldest`."),
    ] = NewsSortEnum.LATEST,
    size: PageSize = 20,
    index: PageIndex = 1,
    lang: Lang = LanguageEnum.ENGLISH
) -> object:
    return fetch_news(channel, search=search, tag=tag, sort=sort, size=size, index=index, lang=lang.value)


@router.get(
    path="/{news_id}",
    name="api.news.detail",
    response_model=NewsCollectionResponse,
    summary="News article",
    description=(
        "Retrieve one post from the official news page with its full text. "
        "Supports query parameter for localization.\n\n"
        "Path parameters:\n"
        "- **news_id**: Post ID from the news list (`/api/news`).\n\n"
        "Query parameters:\n"
        "- **lang**: Language code for localized content (default: `en`).\n\n"
        "The response includes the post as the only entry of **records**, with the list fields plus:\n"
        "- **data.brief**: Short summary.\n"
        "- **data.body**: Full text as HTML.\n"
        "- **data.author**: Author name and avatar.\n"
        "- **data.video**: YouTube video ID, for posts of kind `video`.\n"
        "- **data.hero**: Heroes the post is about (with `hero_id`, usable with `/api/heroes/{hero_identifier}`), when it names any.\n\n"
        "A post that is not in one of the five official channels answers 404 `NEWS_NOT_FOUND`.\n\n"
        "This endpoint is useful for:\n"
        "- Showing full patch notes or an event guide inside an app.\n"
        "- Sending the text of a new announcement to a chat channel."
    ),
    responses={
        200: {
            "description": "Successful Response",
            "content": {
                "application/json": {
                    "example": {
                        "code": 0,
                        "message": "OK",
                        "data": {
                            "records": [
                                {
                                    "data": {
                                        "author": {
                                            "_object": 2667535,
                                            "avatar": "https://akmweb.youngjoygame.com/web/gms/image/fc4c90896123dee44d420c7dcef67482.png",
                                            "id": 2679124,
                                            "name": "Mobile Legends: Bang Bang",
                                        },
                                        "body": "<div class=\"mt-rich-text-root\"><h2>From the Developers</h2><p>...</p></div>",
                                        "brief": "38 PATCH NOTES",
                                        "cover": _EXAMPLE_COVER,
                                        "kind": "article",
                                        "start_time": 1797408000000,
                                        "tag": _EXAMPLE_TAGS,
                                        "title": "2.2.38 PATCH NOTES",
                                    },
                                    "dynamic": {"views": 9444},
                                    "id": 3774759,
                                }
                            ],
                            "total": 1,
                        },
                    }
                }
            },
        },
        404: {
            "description": "No post with that ID in the official channels.",
            "content": {
                "application/json": {
                    "example": {
                        "status": "error",
                        "code": "NEWS_NOT_FOUND",
                        "message": "No news article with id 1 in the official channels.",
                        "timestamp": "2026-12-17T00:00:00Z",
                    }
                }
            },
        },
    },
)
def news_detail(
    news_id: Annotated[
        int,
        Path(title="News ID", description="Post ID from the news list.", ge=1),
    ],
    lang: Lang = LanguageEnum.ENGLISH
) -> object:
    return fetch_news_detail(news_id, lang.value)
