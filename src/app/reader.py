"""The private half of the API: reads the league sites, works out the calculators, and calls the game's server for players.

`src/worker.py` runs it as the Worker `rone-arena-reader`, which has no public address: only the public Worker (`edge/`)
reaches it, through a service binding. The website is not here (it is files, see `scripts/build_site.py`), which keeps the
Worker small enough for the free plan. Locally, `app.main` serves everything at once.
"""
from __future__ import annotations

from fastapi import FastAPI

from app.api.routers.addon import router as addon_router
from app.api.routers.esports import router as esports_router
from app.api.routers.user import router as user_router
from app.core.errors import add_error_handlers

app = FastAPI(title="Rone Arena reader", docs_url=None, redoc_url=None, openapi_url=None)
for router in (esports_router, addon_router, user_router):
    app.include_router(router)
add_error_handlers(app)
