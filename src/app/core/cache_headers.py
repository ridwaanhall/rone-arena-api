"""Let browsers and shared caches keep public API answers for a few minutes.

Hero, academy, esports and support data is the same for every caller and changes at most a few times a day, so a
successful GET answer carries ``Cache-Control: public, max-age=300``. A site that calls the API from the
browser then asks once per page and visitor instead of on every reload, and Cloudflare in front of a
caller's own site can share one answer between its visitors.

Never cached: user endpoints (personal, token in the header), the addon tools (the IP lookup answers per
visitor), anything sent with an Authorization header or cookies, errors, and answers that already say how
to be cached.

Every other answer that says nothing about caching is marked ``Cache-Control: private``. The Worker runs behind
Cloudflare's Workers Cache (``cache`` in wrangler.jsonc), a shared cache that keeps a 200 with no caching header for
2 hours by its own rule, so an answer that must never be shared (the IP lookup, a user's profile, a web page that
answers in HTML or markdown) has to say so. A shared answer also always carries ``Access-Control-Allow-Origin: *``:
one stored copy serves every caller, and the first one may have sent no ``Origin``.

A shared answer (a GET that ends in 200) also carries an ``ETag``, a hash of its body. A caller that sends it back in
``If-None-Match`` gets ``304 Not Modified`` with no body when the answer has not changed, so re-checking data costs a
few hundred bytes instead of the whole answer. Workers Cache answers the same question from its stored copy. The
comparison is weak (RFC 9110): Cloudflare turns the tag into ``W/"..."`` when it compresses an answer.
"""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.upstream_cache import stop_times, stop_tracking, track_stale, track_times

PUBLIC_MAX_AGE = 300
# A stale answer may be shown for this long while a fresh one is fetched in the background.
STALE_WHILE_REVALIDATE = 60
PUBLIC_PREFIXES = ("/api/heroes", "/api/academy", "/api/esports/", "/api/news", "/api/media", "/api/lore", "/api/patches", "/api/search", "/api/feeds", "/api/buckme")
PUBLIC_CACHE_CONTROL = f"public, max-age={PUBLIC_MAX_AGE}, stale-while-revalidate={STALE_WHILE_REVALIDATE}"

# Reference data changes only with a game patch, so it is kept 6 hours (Arena Academy's REFERENCE_TTL does the
# same): items, emblems, spells, roles, ranks, the hero list and positions. Hero statistics such as
# /api/heroes/rank change daily and keep the 5 minutes above. Matching is exact: /api/heroes is the list only.
# A published patch's notes never change, so /api/patches/{version} and a hero's patch history
# (/api/heroes/{hero}/patches, which reads every patch one after another: 6 to 8 s on a fresh Worker copy) are kept
# 6 hours too; the patch list and /api/patches/latest keep 5 minutes, so a new patch shows up there first.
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
    """Patch-only data: one of REFERENCE_PATHS, a single rank under /api/academy/ranks/, one patch by version, or a
    hero's patch history."""
    path = path.rstrip("/") or "/"
    if path in REFERENCE_PATHS or path.startswith("/api/academy/ranks/"):
        return True
    parts = path.split("/")
    # ["", "api", "patches", version] or ["", "api", "heroes", hero, "patches"]
    if len(parts) == 4 and parts[2] == "patches":
        return parts[3] != "latest"
    return len(parts) == 5 and parts[2] == "heroes" and parts[4] == "patches"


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


PRIVATE_CACHE_CONTROL = "private"


def _has_header(headers: list[tuple[bytes, bytes]], name: bytes) -> bool:
    return any(key.lower() == name for key, _ in headers)


def entity_tag(body: bytes) -> bytes:
    """A strong tag for this exact body: the same answer always gets the same tag, on both hosts."""
    return b'"' + hashlib.blake2b(body, digest_size=16).hexdigest().encode() + b'"'


def _opaque(tag: bytes) -> bytes:
    tag = tag.strip()
    return tag[2:] if tag[:2] in (b"W/", b"w/") else tag


def tag_matches(if_none_match: bytes, tag: bytes) -> bool:
    """Weak comparison of an If-None-Match list against ``tag``: ``W/"x"`` matches ``"x"``, and ``*`` matches anything."""
    wanted = _opaque(tag)
    for candidate in if_none_match.split(b","):
        candidate = candidate.strip()
        if candidate == b"*" or (candidate and _opaque(candidate) == wanted):
            return True
    return False


def _request_header(scope: Scope, name: bytes) -> bytes | None:
    for key, value in scope.get("headers", []):
        if key.lower() == name:
            return value
    return None


# A 304 describes the stored answer without carrying it, so it drops the headers that describe a body.
_BODY_HEADERS = {b"content-length", b"content-type", b"content-encoding", b"transfer-encoding"}


class PublicCacheHeaders:
    """A plain ASGI middleware: it sets the caching headers of HTTP answers and tags shared GET answers (ETag, 304)."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        if not is_public_request(scope):
            await self.app(scope, receive, self._private(send))
            return

        marks, token = track_stale()
        times, time_token = track_times()
        tagged = scope["method"] == "GET"
        held: Message | None = None
        chunks: list[bytes] = []

        async def send_tagged(message: Message) -> None:
            """Hold a 200 until its whole body is in, then send it with an ETag, or a 304 when the caller has it."""
            nonlocal held
            if message["type"] == "http.response.start":
                if message["status"] != 200:
                    await send(message)
                    return
                held = message
                return
            if held is None or message["type"] != "http.response.body":
                await send(message)
                return
            chunks.append(message.get("body", b""))
            if message.get("more_body", False):
                return
            body = b"".join(chunks)
            tag = entity_tag(body)
            headers = [(key, value) for key, value in held.get("headers", []) if key.lower() != b"etag"]
            headers.append((b"etag", tag))
            if_none_match = _request_header(scope, b"if-none-match")
            if if_none_match is not None and tag_matches(if_none_match, tag):
                headers = [(key, value) for key, value in headers if key.lower() not in _BODY_HEADERS]
                await send({"type": "http.response.start", "status": 304, "headers": headers})
                await send({"type": "http.response.body", "body": b""})
                return
            await send({**held, "headers": headers})
            await send({"type": "http.response.body", "body": body})

        downstream = send_tagged if tagged else send

        async def send_with_cache(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                if _has_header(headers, b"cache-control"):
                    pass
                elif message["status"] == 200:
                    headers.append((b"cache-control", public_cache_control(scope["path"]).encode()))
                else:
                    headers.append((b"cache-control", PRIVATE_CACHE_CONTROL.encode()))
                if message["status"] == 200:
                    headers = [(key, value) for key, value in headers if key.lower() != b"access-control-allow-origin"]
                    headers.append((b"access-control-allow-origin", b"*"))
                    if marks:
                        headers.append((STALE_HEADER, b"STALE"))
                    if times and min(times) > 0:
                        iso = datetime.fromtimestamp(min(times), timezone.utc).isoformat(timespec="milliseconds")
                        headers.append((b"x-rone-fetched-at", iso.replace("+00:00", "Z").encode()))
                message = {**message, "headers": headers}
            await downstream(message)

        try:
            await self.app(scope, receive, send_with_cache)
        finally:
            stop_times(time_token)
            stop_tracking(token)

    @staticmethod
    def _private(send: Send) -> Send:
        """Mark an answer that says nothing about caching as private, so no shared cache keeps it."""

        async def send_private(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                if not _has_header(headers, b"cache-control"):
                    headers.append((b"cache-control", PRIVATE_CACHE_CONTROL.encode()))
                    message = {**message, "headers": headers}
            await send(message)

        return send_private
