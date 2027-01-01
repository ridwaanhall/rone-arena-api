"""The private half of the API: reads the league sites, works out the calculators, and calls the game's server for players.

`src/worker.py` runs it as the Worker `rone-arena-reader`, which has no public address: only the public Worker (`edge/`)
reaches it, through a service binding. The website is not here (it is files, see `scripts/build_site.py`), which keeps the
Worker small enough for the free plan. Locally, `app.main` serves everything at once.
"""
from __future__ import annotations

from functools import cache
from urllib.parse import urlsplit

from fastapi import FastAPI, Query
from fastapi.responses import JSONResponse

from app.api.routers.academy import router as academy_router
from app.api.routers.addon import router as addon_router
from app.api.routers.esports import router as esports_router
from app.api.routers.heroes import router as heroes_router, voice_from_story
from app.core.enums import LoreLanguageEnum
from app.api.routers.user import router as user_router
from app.core.errors import add_error_handlers
from app.core.exceptions import AppError
from app.core.security import ADDRESS_KEY, BasePathProvider, BaseUserPathProvider, UpstreamProvider


@cache
def _private_values() -> tuple[bytes, ...]:
    # Resolved only on first use, never while Cloudflare snapshots the app.
    addresses = [
        BaseUserPathProvider.get_base_url_path_auth(), BaseUserPathProvider.get_base_url_path_stats(),
        BaseUserPathProvider.get_base_url_path_data(), *(UpstreamProvider.get(k) for k in ("game_base", "ratings_base", "lore_base")),
    ]
    private = [ADDRESS_KEY, BasePathProvider.get_base_path(), BasePathProvider.get_base_path_academy(), BasePathProvider.get_base_path_ratings()]
    private.extend(host for address in addresses if (host := urlsplit(address).hostname))
    return tuple(value.lower().encode() for value in private if value)


class PublicGameResponse(JSONResponse):
    """Never let a reflected private address become a shared answer."""

    def render(self, content) -> bytes:
        body = super().render(content)
        lower = body.lower()
        if any(value in lower for value in _private_values()):
            raise AppError(status_code=502, code="UPSTREAM_INVALID_RESPONSE", message="Failed to fetch data")
        return body


app = FastAPI(title="Rone Arena reader", docs_url=None, redoc_url=None, openapi_url=None)
for router in (esports_router, addon_router, user_router):
    app.include_router(router)
for router in (heroes_router, academy_router):
    app.include_router(router, default_response_class=PublicGameResponse)
add_error_handlers(app)


@app.get("/internal/story/{hero_id}", response_class=PublicGameResponse, include_in_schema=False)
def collected_story(hero_id: int, slug: str = Query(min_length=1, max_length=120),
                    lang: LoreLanguageEnum = LoreLanguageEnum.ENGLISH, voice: bool = False):
    """The private binding has already resolved the hero from the saved English profile."""
    from app.services.lore import fetch_hero_story

    story = fetch_hero_story(slug, lang)
    return voice_from_story(hero_id, story) if voice else story
