from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path, Query

from app.api import lore_examples as examples
from app.api.dependencies import require_api_available
from app.api.params import PageIndex
from app.core.enums import (
    LoreCollectionTabEnum,
    LoreEventEnum,
    LoreFeedEnum,
    LoreLanguageEnum,
    LoreSortEnum,
)
from app.schemas.lore import LoreResponse
from app.utils.client_ip import bind_client_ip

# The service (about 600 lines of reshaping) is imported on first use, not at startup: the Worker snapshots the memory
# of everything imported at startup, and that snapshot has a hard cap (CLAUDE.md, "Worker constraints").
def _lore():  # noqa: ANN202
    from app.services import lore

    return lore


router = APIRouter(
    prefix="/api/lore",
    tags=["lore"],
    dependencies=[
        Depends(require_api_available),
        Depends(bind_client_ip)
    ]
)

LoreLang = Annotated[
    LoreLanguageEnum,
    Query(
        title="Language",
        description="Language of the lore: `en`, `id`, `ms` (Malay), `pt` (Portuguese) or `es`. Texts not yet translated come in English.",
    ),
]
LoreSize = Annotated[int, Query(title="Page Size", description="Number of items per page (1 to 100).", ge=1, le=100)]

_LANG_DOC = "- **lang**: `en` (default), `id`, `ms` (Malay), `pt` (Portuguese) or `es`.\n"
_PAGE_DOC = (
    "- **size**: Number of items per page (1 to 100).\n"
    "- **index**: Page index (starting from 1).\n"
)
_LIST_DOC = (
    "Lists carry **index**, **size**, **count** (items on this page) and **has_more**; the lore site gives no "
    "totals, so keep paging while `has_more` is true. Every item has a **detail** path to its own endpoint.\n\n"
)


def _ok(example: dict[str, Any]) -> dict[int | str, dict[str, Any]]:
    return {200: {"description": "Successful Response", "content": {"application/json": {"example": example}}}}


def _ok_or_missing(example: dict[str, Any], message: str) -> dict[int | str, dict[str, Any]]:
    missing = {"status": "error", "code": "LORE_NOT_FOUND", "message": message, "timestamp": "2026-12-17T00:00:00Z"}
    return {
        **_ok(example),
        404: {"description": "Not in the lore", "content": {"application/json": {"example": missing}}},
    }


@router.get(
    path="/home",
    name="api.lore.home",
    response_model=LoreResponse,
    summary="Lore home",
    description=(
        "The lore home page: its banner carousel, the featured event pages and the special collection, with the "
        "paths of every section.\n\n"
        "Query parameters:\n"
        f"{_LANG_DOC}\n"
        "The response includes:\n"
        "- **banners**: Carousel cards. **kind** is `hero`, `region` or `collection` (then **collection_type** is "
        "`side-story`, `teaser` or `comic`); **slug** and **detail** lead to the item.\n"
        "- **featured**: Themed event pages (**event** for `/api/lore/events/{event}`).\n"
        "- **special_collection**: The collection the home page highlights.\n"
        "- **sections**: Paths of the feed, heroes, regions, collections and metaverse.\n\n"
        "This endpoint is useful for:\n"
        "- Building a lore home screen.\n"
        "- Finding what the game is promoting in its story right now."
    ),
    responses=_ok(examples.HOME),
)
def lore_home(lang: LoreLang = LoreLanguageEnum.ENGLISH) -> object:
    return _lore().fetch_home(lang)


@router.get(
    path="/feed",
    name="api.lore.feed",
    response_model=LoreResponse,
    summary="Lore feed",
    description=(
        "The lore home page's Newest and Hottest lists: heroes, regions and collections in one feed.\n\n"
        "Query parameters:\n"
        "- **tab**: `newest` (default) or `hottest`.\n"
        f"{_PAGE_DOC}{_LANG_DOC}\n"
        f"{_LIST_DOC}"
        "Hottest pages can hold fewer items than **size**, because the game's site drops some cards after paging; "
        "only an empty page ends the list.\n\n"
        "Each record has **id**, **kind** (`hero`, `region`, `collection`), **collection_type**, **slug**, "
        "**title**, **name** (heroes and regions), **image** and **detail**.\n\n"
        "This endpoint is useful for:\n"
        "- Showing the latest story releases.\n"
        "- Ranking the most read lore."
    ),
    responses=_ok(examples.FEED),
)
def lore_feed(
    tab: Annotated[LoreFeedEnum, Query(title="Tab", description="`newest` or `hottest`.")] = LoreFeedEnum.NEWEST,
    size: LoreSize = 20,
    index: PageIndex = 1,
    lang: LoreLang = LoreLanguageEnum.ENGLISH,
) -> object:
    return _lore().fetch_feed(tab, size=size, index=index, lang=lang)


@router.get(
    path="/heroes",
    name="api.lore.heroes",
    response_model=LoreResponse,
    summary="Lore heroes",
    description=(
        "Every hero with a story page, newest first, 15 per page (the game's site has no other page size).\n\n"
        "Query parameters:\n"
        "- **index**: Page index (starting from 1).\n"
        f"{_LANG_DOC}\n"
        f"{_LIST_DOC}"
        "Each record has **id** (the lore entry, not the hero ID), **slug** (for `/api/lore/heroes/{slug}`), "
        "**name**, **title** (e.g., `Moonlight Archer`), **image** and **detail**.\n\n"
        "This endpoint is useful for:\n"
        "- Listing every hero story.\n"
        "- Finding a hero's lore slug."
    ),
    responses=_ok(examples.HEROES),
)
def lore_heroes(index: PageIndex = 1, lang: LoreLang = LoreLanguageEnum.ENGLISH) -> object:
    return _lore().fetch_heroes(index=index, lang=lang)


@router.get(
    path="/heroes/{slug}",
    name="api.lore.hero",
    response_model=LoreResponse,
    summary="Hero story",
    description=(
        "A hero's story page. For a hero ID or name, `/api/heroes/{hero_identifier}/lore` finds the slug for you.\n\n"
        "Path parameters:\n"
        "- **slug**: The hero's lore slug from `/api/lore/heroes` (e.g., `Miya`, `Lancelot`, `XBorg`), "
        "case-insensitive.\n\n"
        "Query parameters:\n"
        f"{_LANG_DOC}\n"
        "The response includes:\n"
        "- **hero_id**: The hero's ID in `/api/heroes`.\n"
        "- **name**, **title**, **quote** (voice line) and **voice** (its audio file).\n"
        "- **content**: The biography, as blocks: `{\"type\": \"text\", \"text\"}` or `{\"type\": \"image\", \"image\"}`.\n"
        "- **chapters**: Extra story chapters (**title**, **content**); empty for most heroes.\n"
        "- **role**: The hero's role and its picture.\n"
        "- **relations**: Related heroes and how (e.g., `lover`), with **detail** paths.\n"
        "- **regions**: Regions the hero belongs to, when the site names them.\n"
        "- **images**: Backgrounds and share pictures.\n"
        "- **url**: The page on the game's lore site.\n\n"
        "This endpoint is useful for:\n"
        "- Reading a hero's full story.\n"
        "- Showing relationships between heroes."
    ),
    responses=_ok_or_missing(examples.HERO, "Hero 'Nobody' was not found in the lore."),
)
def lore_hero(
    slug: Annotated[str, Path(title="Slug", description="Hero lore slug, e.g. `Miya`.", min_length=1, max_length=64)],
    lang: LoreLang = LoreLanguageEnum.ENGLISH,
) -> object:
    return _lore().fetch_hero_story(slug, lang)


@router.get(
    path="/regions",
    name="api.lore.regions",
    response_model=LoreResponse,
    summary="Lore regions",
    description=(
        "The regions of the Land of Dawn with a lore page.\n\n"
        "Query parameters:\n"
        f"{_PAGE_DOC}{_LANG_DOC}\n"
        f"{_LIST_DOC}"
        "Each record has **id**, **slug** (for `/api/lore/regions/{slug}`), **name**, **image**, **name_image** "
        "(the region's name drawn as a logo), **banner** and **detail**.\n\n"
        "This endpoint is useful for:\n"
        "- Building a world map or region index."
    ),
    responses=_ok(examples.REGIONS),
)
def lore_regions(size: LoreSize = 20, index: PageIndex = 1, lang: LoreLang = LoreLanguageEnum.ENGLISH) -> object:
    return _lore().fetch_regions(size=size, index=index, lang=lang)


@router.get(
    path="/regions/{slug}",
    name="api.lore.region",
    response_model=LoreResponse,
    summary="Region",
    description=(
        "A region's page: its introduction, the heroes who live there and its history in sections.\n\n"
        "Path parameters:\n"
        "- **slug**: The region's slug from `/api/lore/regions` (e.g., `Eruditio`, `AgeltaDrylands`).\n\n"
        "Query parameters:\n"
        f"{_LANG_DOC}\n"
        "The response includes:\n"
        "- **name**, **name_image**, **image** and **content** (the introduction, as blocks).\n"
        "- **heroes**: Heroes of the region, each with a **detail** path to their story.\n"
        "- **sections**: Chapters (**title**, **icon**), each with **pages** (**subtitle**, **image**, "
        "**image_large**, **content**).\n"
        "- **images**: Backgrounds and share pictures.\n"
        "- **url**: The page on the game's lore site.\n\n"
        "This endpoint is useful for:\n"
        "- Reading the history and factions of a region."
    ),
    responses=_ok_or_missing(examples.REGION, "Region 'Nowhere' was not found in the lore."),
)
def lore_region(
    slug: Annotated[str, Path(title="Slug", description="Region slug, e.g. `Eruditio`.", min_length=1, max_length=64)],
    lang: LoreLang = LoreLanguageEnum.ENGLISH,
) -> object:
    return _lore().fetch_region(slug, lang)


@router.get(
    path="/collections",
    name="api.lore.collections",
    response_model=LoreResponse,
    summary="Lore collections",
    description=(
        "The collections page: side stories, teaser videos and comics.\n\n"
        "Query parameters:\n"
        "- **tab**: `all` (default), `teaser`, `side-story` or `comic`.\n"
        "- **sort**: `newest` (default), `oldest` or `hottest`.\n"
        f"{_PAGE_DOC}{_LANG_DOC}\n"
        f"{_LIST_DOC}"
        "Each record has **id** (for `/api/lore/collections/{collection_id}`), **type** (`side-story`, `teaser`, "
        "`comic`), **title**, **subtitle** (the heroes or series it is about), **image** and **detail**.\n\n"
        "This endpoint is useful for:\n"
        "- Browsing every comic, teaser and side story."
    ),
    responses=_ok(examples.COLLECTIONS),
)
def lore_collections(
    tab: Annotated[LoreCollectionTabEnum, Query(title="Tab", description="`all`, `teaser`, `side-story` or `comic`.")] = LoreCollectionTabEnum.ALL,
    sort: Annotated[LoreSortEnum, Query(title="Sort", description="`newest`, `oldest` or `hottest`.")] = LoreSortEnum.NEWEST,
    size: LoreSize = 20,
    index: PageIndex = 1,
    lang: LoreLang = LoreLanguageEnum.ENGLISH,
) -> object:
    return _lore().fetch_collections(tab, sort, size=size, index=index, lang=lang)


@router.get(
    path="/collections/{collection_id}",
    name="api.lore.collection",
    response_model=LoreResponse,
    summary="Collection",
    description=(
        "One collection: a side story's text, a teaser's video or a comic's pages.\n\n"
        "Path parameters:\n"
        "- **collection_id**: Collection ID from `/api/lore/collections` (e.g., `110`).\n\n"
        "Query parameters:\n"
        f"{_LANG_DOC}\n"
        "The response includes:\n"
        "- **type**: `side-story`, `teaser` or `comic`; **title**, **subtitle** and **image**.\n"
        "- **content**: A side story's text, as blocks (empty for the other types).\n"
        "- **video**: A teaser's **url** (YouTube) and **description**.\n"
        "- **pages**: A comic's page images, in reading order.\n"
        "- **heroes**: Heroes it features, with **detail** paths to their stories.\n"
        "- **related**: Related collections.\n"
        "- **next**: The next collection on the site.\n"
        "- **likes**: How many players liked it.\n"
        "- **url**: The page on the game's lore site.\n\n"
        "This endpoint is useful for:\n"
        "- Reading a comic or side story, or embedding a teaser."
    ),
    responses=_ok_or_missing(examples.COLLECTION, "Collection 999999 was not found in the lore."),
)
def lore_collection(
    collection_id: Annotated[int, Path(title="Collection ID", description="Collection ID, e.g. `110`.", ge=1)],
    lang: LoreLang = LoreLanguageEnum.ENGLISH,
) -> object:
    return _lore().fetch_collection(collection_id, lang)


@router.get(
    path="/metaverse",
    name="api.lore.metaverse",
    response_model=LoreResponse,
    summary="Metaverse",
    description=(
        "The Sephirah Universe (the lore site's Metaverse page): an alternate world where heroes are superheroes.\n\n"
        "Query parameters:\n"
        f"{_LANG_DOC}\n"
        "The response includes:\n"
        "- **title**, **description**, **image** and **world** (the setting).\n"
        "- **heroes** and **villains**: **name**, **title** and **biography** (villains), **avatar**, **image**, "
        "**height**, **age**, **hobbies**, **personality**, **ability**, **video** and **comic_covers**.\n"
        "- **artwork**: Official paintings.\n"
        "- **fan_comics**: Community comics with their **author**.\n"
        "- **animations**: Animated episodes, each a collection (**detail**).\n\n"
        "This endpoint is useful for:\n"
        "- Showing the Sephirah Universe characters and their profiles."
    ),
    responses=_ok(examples.METAVERSE),
)
def lore_metaverse(lang: LoreLang = LoreLanguageEnum.ENGLISH) -> object:
    return _lore().fetch_metaverse(lang)


@router.get(
    path="/events/{event}",
    name="api.lore.event",
    response_model=LoreResponse,
    summary="Lore event page",
    description=(
        "A themed event page of the lore site, featured on its home page.\n\n"
        "Path parameters:\n"
        "- **event**: `forsaken-light` (heroes of the Forsaken Light, with their stories, comics and films) or "
        "`necrokeep` (the Necrokeep archive: characters, places, creatures, a song, comics and films).\n\n"
        "Query parameters:\n"
        f"{_LANG_DOC}\n"
        "The response includes **share** (title, description, image) and the event's own sections:\n"
        "- `forsaken-light`: **heroes**, each with **race**, **birthplace**, **birthday**, **likes**, **story**, "
        "**comic** (a collection) and **video**.\n"
        "- `necrokeep`: **characters** (profiles, **voice**, **story**), **places**, **creatures**, **song**, "
        "**comics** and **videos**, plus **ended_at** and the page's **music**.\n\n"
        "This endpoint is useful for:\n"
        "- Reading the event stories that are not on the regular hero pages."
    ),
    responses=_ok(examples.EVENT),
)
def lore_event(
    event: Annotated[LoreEventEnum, Path(title="Event", description="`forsaken-light` or `necrokeep`.")],
    lang: LoreLang = LoreLanguageEnum.ENGLISH,
) -> object:
    return _lore().fetch_event(event, lang)
