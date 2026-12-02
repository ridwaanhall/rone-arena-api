"""Cloudflare Python Workers entry point (see wrangler.jsonc).

Cloudflare imports this module at deploy time and snapshots the result, so the
work done here (building the OpenAPI catalog, compiling templates) is paid once
per deploy instead of on the first request of every isolate.
"""

import js  # pyright: ignore[reportMissingImports]  # only exists in the Workers runtime (Pyodide)
from workers import Response, WorkerEntrypoint, asgi

from app.core.config import ALTERNATIVE_ENDPOINT_URL
from app.core.fallback import FALLBACK_STATUSES, backup_url, edge_browser_cache_control, edge_cache_seconds, edge_cacheable, redirect_headers
from app.main import app
from app.utils.client_ip import reset_edge_geo, set_edge_geo
from app.web.warm import warm

warm(app)


def _edge_geo(request) -> dict[str, str | None] | None:
    cf = getattr(request, "cf", None)
    if not cf:
        return None
    country = getattr(cf, "country", None)
    if not country:
        return None
    return {
        "city": getattr(cf, "city", None) or None,
        "state": getattr(cf, "region", None) or None,
        "country": str(country).lower(),
    }


class Default(WorkerEntrypoint):
    async def fetch(self, request):
        # The ASGI scope carries no request.cf, so hand the visitor's location
        # to the app through a ContextVar (the app task copies this context).
        url = str(request.url)
        cacheable = edge_cacheable(str(request.method), url)
        if cacheable:
            hit = await _edge_match(url)
            if hit:
                return _edge_answer(hit, url)
        token = set_edge_geo(_edge_geo(request))
        try:
            response = await asgi.fetch(app, request, self.env, self.ctx)
        except Exception:
            # The app crashed: send the caller to the same path on the backup host.
            fallback = _to_backup(request, "exception")
            if fallback is None:
                raise
            return fallback
        finally:
            reset_edge_geo(token)
        if response.status in FALLBACK_STATUSES:
            return _to_backup(request, f"status-{response.status}") or response
        if cacheable and response.status == 200:
            _edge_store(self.ctx, url, response)
        return response


async def _edge_match(url: str):
    """The answer kept in this data center's cache, or None. A cache problem never fails the request."""
    try:
        return await js.caches.default.match(url)
    except Exception:
        return None


def _edge_answer(hit, url: str):
    """A cached answer, rebuilt so its caching headers are ours.

    Returned as it comes out of the Cache API, a hit was sent with the zone's Browser Cache TTL
    (``max-age=14400``, 4 hours), not the 5 minutes it was stored with, and browsers kept esports data that long.
    """
    try:
        answer = js.Response.new(hit.body, hit)
        answer.headers.set("Cache-Control", edge_browser_cache_control(url))
        # One stored answer serves every caller, and it may come from a request without an Origin (no CORS header at
        # all) or from another site's. The API is open to every origin, so say that on each hit.
        answer.headers.set("Access-Control-Allow-Origin", "*")
        return answer
    except Exception:
        return hit


def _edge_store(ctx, url: str, response) -> None:
    try:
        copy = js.Response.new(response.clone().body, response)
        copy.headers.set("Cache-Control", f"public, max-age={edge_cache_seconds(url)}")
        copy.headers.set("X-Rone-Edge-Cache", "HIT")
        ctx.waitUntil(js.caches.default.put(url, copy))
    except Exception:
        pass


def _to_backup(request, reason: str) -> Response | None:
    location = backup_url(str(request.url), ALTERNATIVE_ENDPOINT_URL)
    if location is None:
        return None
    return Response("", status=307, headers=redirect_headers(location, reason))
