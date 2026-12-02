"""Where a request that failed on this host is sent instead: the same path on the backup host.

Used by `src/worker.py` (Cloudflare Workers). When the app raises, or answers with a server
error that another host could avoid, the Worker answers 307 to the same path and query on
ALTERNATIVE_ENDPOINT_URL, which runs the same app. A 307 tells clients to repeat the same
method and body there. 503 is left alone: it means maintenance or high traffic (with its own
`alternative_endpoint`) or a deployment without its access keys, which the body explains.
"""
from __future__ import annotations

from urllib.parse import urlsplit, urlunsplit

from app.core.cache_headers import PUBLIC_CACHE_CONTROL, REFERENCE_MAX_AGE, is_reference_path, public_cache_control

# Server errors worth retrying elsewhere: a crash, a bad upstream answer, an upstream timeout.
FALLBACK_STATUSES = frozenset({500, 502, 504})


def backup_url(url: str, backup: str) -> str | None:
    """``url`` moved to the backup host, or None when there is no backup or it is this host."""
    target = urlsplit(backup)
    source = urlsplit(url)
    if not target.scheme or not target.netloc or source.netloc.lower() == target.netloc.lower():
        return None
    return urlunsplit((target.scheme, target.netloc, source.path, source.query, ""))


def redirect_headers(location: str, reason: str) -> dict[str, str]:
    # no-store: a cached redirect would keep sending visitors away after this host recovers.
    return {"Location": location, "Cache-Control": "no-store", "X-Rone-Fallback": reason}


# ---- shared edge cache

# Esports answers come from scraping big league pages. The app keeps them for 5 minutes per Worker copy
# (isolate), but every new copy has to scrape once, and that first scrape can use the whole CPU budget.
# Cloudflare's Cache API is shared by every copy in a data center, so the Worker keeps successful GET
# answers there for the same 5 minutes and most copies never scrape at all.
EDGE_CACHE_SECONDS = 300
# What a browser is told about an answer served from that cache: the same as a fresh answer.
EDGE_BROWSER_CACHE_CONTROL = PUBLIC_CACHE_CONTROL
# Hero and academy answers too (1.8.7): the same for every caller, and each one saved is a call the game's firewall
# never counts against the Worker's address.
EDGE_CACHE_PREFIXES = ("/api/esports/", "/api/heroes", "/api/academy")


def edge_cache_seconds(url: str) -> int:
    """How long the edge cache keeps an answer: 6 hours for patch-only reference data, else 5 minutes."""
    return REFERENCE_MAX_AGE if is_reference_path(urlsplit(url).path) else EDGE_CACHE_SECONDS


def edge_browser_cache_control(url: str) -> str:
    """What a browser is told about an answer served from the edge cache: the same as a fresh answer."""
    return public_cache_control(urlsplit(url).path)


def edge_cacheable(method: str, url: str) -> bool:
    return method.upper() == "GET" and urlsplit(url).path.startswith(EDGE_CACHE_PREFIXES)
