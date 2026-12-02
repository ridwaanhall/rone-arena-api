"""Let browsers and shared caches keep public API answers for a few minutes.

Hero, academy, esports and support data is the same for every caller and changes at most a few times a day, so a
successful GET answer carries ``Cache-Control: public, max-age=300``. A site that calls the API from the
browser then asks once per page and visitor instead of on every reload, and Cloudflare in front of a
caller's own site can share one answer between its visitors.

Never cached: user endpoints (personal, token in the header), the addon tools (the IP lookup answers per
visitor), anything sent with an Authorization header or cookies, errors, and answers that already say how
to be cached.
"""
from __future__ import annotations

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.upstream_cache import stop_tracking, track_stale

PUBLIC_MAX_AGE = 300
# A stale answer may be shown for this long while a fresh one is fetched in the background.
STALE_WHILE_REVALIDATE = 60
PUBLIC_PREFIXES = ("/api/heroes", "/api/academy", "/api/esports/", "/api/support")
PUBLIC_CACHE_CONTROL = f"public, max-age={PUBLIC_MAX_AGE}, stale-while-revalidate={STALE_WHILE_REVALIDATE}"

# Reference data changes only with a game patch, so it is kept 6 hours (Arena Academy's REFERENCE_TTL does the
# same): items, emblems, spells, roles, ranks, the hero list and positions. Hero statistics such as
# /api/heroes/rank change daily and keep the 5 minutes above. Matching is exact: /api/heroes is the list only.
REFERENCE_MAX_AGE = 6 * 3600
REFERENCE_PATHS = (
    "/api/academy/equipment",
    "/api/academy/equipment/expanded",
    "/api/academy/emblems",
    "/api/academy/spells",
    "/api/academy/roles",
    "/api/academy/ranks",
    "/api/heroes",
    "/api/heroes/positions",
)
REFERENCE_CACHE_CONTROL = f"public, max-age={REFERENCE_MAX_AGE}, stale-while-revalidate={STALE_WHILE_REVALIDATE}"


def is_reference_path(path: str) -> bool:
    """Patch-only data: one of REFERENCE_PATHS, or a single rank under /api/academy/ranks/."""
    path = path.rstrip("/") or "/"
    return path in REFERENCE_PATHS or path.startswith("/api/academy/ranks/")


def public_cache_control(path: str) -> str:
    return REFERENCE_CACHE_CONTROL if is_reference_path(path) else PUBLIC_CACHE_CONTROL
# Says an answer is an older copy kept on the server, sent because the game's server refused (`core/upstream_cache.py`).
STALE_HEADER = b"x-rone-upstream-cache"


def is_public_request(scope: Scope) -> bool:
    if scope["type"] != "http" or scope["method"] not in ("GET", "HEAD"):
        return False
    if not scope["path"].startswith(PUBLIC_PREFIXES):
        return False
    return not any(name in (b"authorization", b"cookie") for name, _ in scope.get("headers", []))


class PublicCacheHeaders:
    """A plain ASGI middleware: it only touches the response start of the requests it covers."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if not is_public_request(scope):
            await self.app(scope, receive, send)
            return

        marks, token = track_stale()

        async def send_with_cache(message: Message) -> None:
            if message["type"] == "http.response.start" and message["status"] == 200:
                headers = list(message.get("headers", []))
                if not any(name.lower() == b"cache-control" for name, _ in headers):
                    headers.append((b"cache-control", public_cache_control(scope["path"]).encode()))
                if marks:
                    headers.append((STALE_HEADER, b"STALE"))
                message = {**message, "headers": headers}
            await send(message)

        try:
            await self.app(scope, receive, send_with_cache)
        finally:
            stop_tracking(token)
