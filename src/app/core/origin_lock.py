"""Answer data calls only for the public Worker (`edge/`) once ``ORIGIN_KEY`` is set.

The Worker checks API keys and sends stored answers. This app only does the parsing behind it, so a caller who came here
directly would skip the keys and make a league's site work. Pages, the docs and the open paths are not affected.
"""
from __future__ import annotations

import hmac

from starlette.requests import Request
from starlette.types import ASGIApp, Receive, Scope, Send

from app.core import config
from app.core.exceptions import AppError

HEADER = "x-rone-origin-key"
_DATA_PREFIXES = (
    "/api/heroes", "/api/academy", "/api/user", "/api/addon", "/api/esports", "/api/news", "/api/media", "/api/lore",
    "/api/patches", "/api/search", "/api/feeds",
)


def from_worker(scope: Scope) -> bool:
    """The call carries the key that only the public Worker has."""
    sent = next((value for name, value in scope["headers"] if name.lower() == HEADER.encode()), b"")
    return bool(config.ORIGIN_KEY) and hmac.compare_digest(sent, config.ORIGIN_KEY.encode())


def _allowed(scope: Scope) -> bool:
    if scope["type"] != "http" or not config.ORIGIN_KEY or not scope["path"].startswith(_DATA_PREFIXES):
        return True
    if scope["method"] == "OPTIONS":
        return True
    return from_worker(scope)


class OriginLock:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if _allowed(scope):
            await self.app(scope, receive, send)
            return
        from app.main import app_error_handler

        address = config.BASE_URL.rstrip("/")
        error = AppError(
            status_code=403,
            code="USE_PUBLIC_ADDRESS",
            message=f"This address no longer answers API calls. Use {address}/api with your API key.",
        )
        response = await app_error_handler(Request(scope), error)
        await response(scope, receive, send)
