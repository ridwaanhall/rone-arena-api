from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.dependencies import require_api_available
from app.api.params import Lang
from app.core.enums import LanguageEnum, SearchTypeEnum
from app.utils.client_ip import bind_client_ip

router = APIRouter(
    prefix="/api/search",
    tags=["addon"],
    dependencies=[Depends(require_api_available), Depends(bind_client_ip)],
)

_EXAMPLE = {
    "code": 0,
    "message": "OK",
    "data": {
        "query": "blade",
        "total": 2,
        "results": {
            "heroes": [],
            "items": [
                {
                    "type": "item",
                    "id": 2009,
                    "name": "Blade of Despair",
                    "image": "https://akmweb.youngjoygame.com/web/svnres/img/mlbb/homepage/100_1d6ef5f4c6f8d2d1ed6f4c0e1c4b2b1a.png",
                    "detail": "/api/academy/equipment",
                }
            ],
            "spells": [],
            "emblems": [],
            "news": [],
            "videos": [
                {
                    "type": "video",
                    "id": 3771099,
                    "name": "Hero Spotlight | Fanny | Blade Dancer",
                    "image": "https://akmweb.youngjoygame.com/web/gms/image/f5f8e6c24c3dd560836df725b08cf05f.jpg",
                    "date": 1796601600000,
                    "detail": "/api/media/videos/3771099",
                }
            ],
        },
    },
}


@router.get(
    path="",
    name="api.search",
    summary="Search",
    description=(
        "Search heroes, items, battle spells, emblems, news and videos at once.\n\n"
        "Query parameters:\n"
        "- **q**: The text to find (2 to 50 characters). Names are matched ignoring case, spaces and punctuation; "
        "news and videos by their title.\n"
        "- **types**: What to search, repeatable: `heroes`, `items`, `spells`, `emblems`, `news`, `videos` "
        "(default: all). Leave out `news` and `videos` for the quickest answer: the others are searched in lists "
        "this API keeps.\n"
        "- **limit**: Results per type (1 to 20, default 5).\n"
        "- **lang**: Language code for localized content (default: `en`).\n\n"
        "The response includes **query**, **total** and **results**, one list per type searched. Each result has "
        "**type**, **id** (its id in the list **detail** names: for an emblem the talent's `giftid`), **name**, "
        "**image** and **detail** (where its full data is in this API); emblems also have **skill_id** (the "
        "talent's skill), news and videos **date**. Names come first when they are the text, then when they start with it.\n\n"
        "This endpoint is useful for:\n"
        "- A search box that finds anything in the game."
    ),
    responses={200: {"description": "Successful Response", "content": {"application/json": {"example": _EXAMPLE}}}},
)
def search(
    q: Annotated[str, Query(title="Search text", description="The text to find.", min_length=2, max_length=50)],
    types: Annotated[
        list[SearchTypeEnum] | None,
        Query(title="Types", description="What to search (repeatable). Default: everything."),
    ] = None,
    limit: Annotated[int, Query(title="Limit", description="Results per type.", ge=1, le=20)] = 5,
    lang: Lang = LanguageEnum.ENGLISH,
) -> object:
    from app.services.search import search as run_search

    return run_search(q, types=list(types or SearchTypeEnum), lang=lang.value, limit=limit)
