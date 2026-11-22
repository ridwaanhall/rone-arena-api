from __future__ import annotations

import hashlib
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from app.core.config import (
    ALTERNATIVE_ENDPOINT_URL,
    ANALYTICS_HOST,
    API_STATUS_MESSAGES,
    DEBUG,
    IS_AVAILABLE,
    IS_HIGH_TRAFFIC,
    IS_MAINTENANCE,
    DATE_AVAILABLE,
    SERVICE_STATUS_KEY,
    PROJECT_VERSION,
    BASE_URL,
    API_URL,
    PUBLIC_API_HOSTS,
    TWITTER_HANDLE,
)
from app.core.images import wsrv_url
from app.core.paths import PUBLIC_DIR
from app.web.credits import DATA_CREDITS
from app.web.openapi_catalog import GROUP_META, WEB_GROUPS, get_group_operations
from app.web.page_cache import page_cached
from app.web.patch_notes import PATCH_NOTES, SECTIONS
from app.web import support
from app.web.showcase import ENTRY_KEYS, SHOWCASE, SUBMIT_URL, format_entry, llm_prompt, with_playground_links

router = APIRouter(tags=["web"])

_WEB_DIR = Path(__file__).resolve().parents[1]
_TEMPLATES_DIR = _WEB_DIR / "templates"
templates = Jinja2Templates(directory=str(_TEMPLATES_DIR))


def _asset_version() -> str:
    """Content hash of the web static files, used as a cache-busting query string.

    Falls back to the project version where `public/` is not on disk (Cloudflare Workers).
    """
    if PUBLIC_DIR is None:
        return PROJECT_VERSION
    digest = hashlib.sha256()
    for path in sorted((PUBLIC_DIR / "static").rglob("*")):
        if path.is_file():
            digest.update(path.read_bytes())
    return digest.hexdigest()[:10]


ASSET_VERSION = _asset_version()

# Search engines should only index the production host; workers.dev, preview
# and local copies of the same pages are marked noindex and point their
# canonical link at production.
SITE_ORIGIN = BASE_URL.rstrip("/")
CANONICAL_HOST = (urlsplit(BASE_URL).hostname or "").lower()
SITE_NAME = "Rone Arena API"
# A designed 1200x630 link-preview card, used when a page has no image of its own (served
# unproxied, see `share_image_url`). Rename the file when the card changes, since share
# platforms cache by URL.
DEFAULT_SHARE_IMAGE = "/images/og/rone-arena-card.png"
DEFAULT_SHARE_SIZE = (1200, 630)


def absolute_url(path: str) -> str:
    return path if path.startswith(("http://", "https://")) else f"{SITE_ORIGIN}{path}"


def markdown_path(path: str) -> str:
    """The markdown twin of a web page (llmstxt.org convention): the URL plus `.md`."""
    return "/index.md" if path in ("", "/") else f"{path.rstrip('/')}.md"


def image_url(path: str) -> str:
    """Absolute, proxied URL of a site image shown on a page (blog art)."""
    return wsrv_url(absolute_url(path))


def share_image_url(path: str) -> str:
    """Absolute URL of a link-preview image (og:image, twitter:image), never proxied.

    Share crawlers fetch it once and cache it; a plain same-site URL avoids depending on the
    proxy being up, fast and allowed by every platform at that moment.
    """
    return absolute_url(path)


# `{{ path | image }}` in templates.
templates.env.filters["image"] = image_url


def _asset_version_for(request: Request) -> str:
    """The `?v=` value for asset URLs.

    On Cloudflare Workers the static files are not on disk, so the deployed version id
    (the CF_VERSION_METADATA binding) busts the cache on every deploy instead.
    """
    env = request.scope.get("env")
    metadata = getattr(env, "CF_VERSION_METADATA", None) if env is not None else None
    version_id = getattr(metadata, "id", None) if metadata is not None else None
    return str(version_id)[:10] if version_id else ASSET_VERSION


def _shared_context(request: Request, current_group: str | None = None) -> dict[str, Any]:
    return {
        "request": request,
        "group_meta": GROUP_META,
        "groups": WEB_GROUPS,
        "current_group": current_group,
        "group_counts": {group: len(get_group_operations(request.app, group)) for group in WEB_GROUPS},
        "current_year": datetime.now(UTC).year,
        "data_credits": DATA_CREDITS,
        "api_version": PROJECT_VERSION,
        "asset_version": _asset_version_for(request),
        "is_available": IS_AVAILABLE,
        "is_maintenance": IS_MAINTENANCE,
        "is_high_traffic": IS_HIGH_TRAFFIC,
        "date_available": DATE_AVAILABLE,
        "alternative_endpoint": ALTERNATIVE_ENDPOINT_URL,
        "maintenance_message": API_STATUS_MESSAGES[SERVICE_STATUS_KEY]["message"],
        "seo_description": "Interactive web interface for the Rone Arena API with endpoint forms, readable response tables, and cURL output.",
        "seo_keywords": "rone arena api, mobile legends data api, web ui, fastapi, openapi, response table",
        "base_url": BASE_URL,
        "is_debug": DEBUG,
        "api_url": API_URL.rstrip("/"),
        "public_api_hosts": PUBLIC_API_HOSTS,
        # Hosts the site's scripts may call (api.js); none under DEBUG, so local runs stay local.
        "api_hosts": [] if DEBUG else PUBLIC_API_HOSTS,
        "is_analytics_host": bool(ANALYTICS_HOST) and (request.url.hostname or "").lower() == ANALYTICS_HOST.lower(),
        "site_name": SITE_NAME,
        "canonical_url": absolute_url(request.url.path),
        "markdown_url": markdown_path(request.url.path),
        "is_indexable": (request.url.hostname or "").lower() == CANONICAL_HOST,
        "og_type": "website",
        "share_image": share_image_url(DEFAULT_SHARE_IMAGE),
        "share_image_type": "image/png",
        "share_image_alt": "Rone Arena API: free game data for Mobile Legends: Bang Bang as JSON",
        "share_image_width": DEFAULT_SHARE_SIZE[0],
        "share_image_height": DEFAULT_SHARE_SIZE[1],
        "twitter_handle": TWITTER_HANDLE,
        "crumbs": [],
        "repository_url": support.REPOSITORY_URL,
    }


def _operations_by_group(app) -> dict[str, list[dict[str, object]]]:
    return {group: get_group_operations(app, group) for group in WEB_GROUPS}


def _showcase_products(operations_by_group: dict[str, list[dict[str, object]]]) -> list[dict[str, object]]:
    web_paths = {
        (str(operation["method"]), str(operation["api_path"])): str(operation["web_path"])
        for operations in operations_by_group.values()
        for operation in operations
    }
    return with_playground_links(web_paths)


def _first_sentence(text: str) -> str:
    """The opening sentence of an endpoint description, as plain text for a meta description."""
    sentence = re.split(r"(?<=\.)\s|\n", text.strip(), maxsplit=1)[0]
    return re.sub(r"[*`]", "", sentence)


def _normalize_path(value: str) -> str:
    normalized = value.rstrip("/")
    return normalized or "/"


@router.get(path="/favicon.ico", include_in_schema=False)
def favicon() -> FileResponse:
    """Browsers ask for /favicon.ico on their own. Cloudflare serves it from Static Assets;
    this route covers the hosts that run the app alone (FastAPI Cloud, local)."""
    if PUBLIC_DIR is None:
        raise HTTPException(status_code=404)
    return FileResponse(PUBLIC_DIR / "favicon.ico", media_type="image/x-icon", headers={"Cache-Control": "public, max-age=604800"})


@router.get(path="/", include_in_schema=False, response_class=HTMLResponse)
@page_cached
def landing_page(request: Request) -> HTMLResponse:
    context = _shared_context(request)
    if IS_AVAILABLE:
        operations_by_group = _operations_by_group(request.app)
        context.update(
            {
                "operations_by_group": operations_by_group,
                "endpoint_total": sum(len(operations) for operations in operations_by_group.values()),
                "products": _showcase_products(operations_by_group),
                "title": "Rone Arena API: Mobile Legends: Bang Bang game data as JSON",
                "web_title": "Home",
                "seo_description": "Free REST API for Mobile Legends: Bang Bang game data: heroes, win rates, builds, counters, academy guides, and player records, with an interactive playground.",
                "seo_keywords": "rone arena, mobile legends data, api docs, web playground, analytics api",
            }
        )
        return templates.TemplateResponse(request, "root/landing_page.html", context)

    if IS_MAINTENANCE:
        context.update(
            {
                "title": "Under Maintenance / Rone Arena API",
                "web_title": "Under Maintenance",
                "seo_description": "Rone Arena API is temporarily unavailable while under maintenance.",
                "seo_keywords": "rone arena api status, maintenance, service unavailable",
            }
        )
    else:
        context.update(
            {
                "title": "503 Service Unavailable / Rone Arena API",
                "web_title": "Service Unavailable",
                "seo_description": "Rone Arena API is temporarily unavailable due to high traffic.",
                "seo_keywords": "rone arena api status, service unavailable, high traffic",
            }
        )
    return templates.TemplateResponse(request, "root/landing_page.html", context, status_code=503)


@router.get(path="/showcase", include_in_schema=False, response_class=HTMLResponse, name="web.showcase")
@page_cached
def showcase_page(request: Request) -> HTMLResponse:
    context = _shared_context(request)
    context.update(
        {
            "title": "Showcase: projects built on the Rone Arena API",
            "web_title": "Showcase",
            "seo_description": "Projects the community built on the Rone Arena API, with the endpoints behind each page. Add your own project with one issue.",
            "seo_keywords": "rone arena api examples, arena academy, arena card, api integration example, showcase",
            "products": _showcase_products(_operations_by_group(request.app)),
            "submit_url": SUBMIT_URL,
            "entry_keys": ENTRY_KEYS,
            "entry_example": format_entry(SHOWCASE[0]),
            "llm_prompt": llm_prompt(context["base_url"]),
        }
    )
    return templates.TemplateResponse(request, "root/showcase_page.html", context)


@router.get(path="/tools/standings", include_in_schema=False, response_class=HTMLResponse, name="web.standings")
@page_cached
def standings_page(request: Request) -> HTMLResponse:
    context = _shared_context(request)
    context.update(
        {
            "title": "Standings simulator: try different results in a pro league table",
            "web_title": "Standings simulator",
            "seo_description": "Change match results and watch the Indonesian, Philippine, Malaysian or Cambodian league table, playoff line and eliminations move. Or build a custom league with any number of teams.",
            "seo_keywords": "standings simulator, league standings calculator, mpl standings, playoff race, tiebreaker, rone arena api",
        }
    )
    return templates.TemplateResponse(request, "root/standings_page.html", context)


@router.get(path="/patch-notes", include_in_schema=False, response_class=HTMLResponse, name="web.patch_notes")
@page_cached
def patch_notes_page(request: Request) -> HTMLResponse:
    context = _shared_context(request)
    context.update(
        {
            "title": "Patch notes: what is new in Rone Arena API",
            "web_title": "Patch notes",
            "seo_description": "What is new, improved, fixed and removed in each Rone Arena API release, in plain words.",
            "seo_keywords": "rone arena api patch notes, changelog, release notes, what is new",
            "releases": PATCH_NOTES,
            "sections": SECTIONS,
        }
    )
    return templates.TemplateResponse(request, "root/patch_notes_page.html", context)


@router.get(path="/support", include_in_schema=False, response_class=HTMLResponse, name="web.support")
@page_cached
def support_page(request: Request) -> HTMLResponse:
    context = _shared_context(request)
    context.update(
        {
            "title": "Support Rone Arena API",
            "web_title": "Support",
            "seo_description": "Ways to support Rone Arena API: sponsorship, one-off donations, and crypto wallets with QR codes.",
            "seo_keywords": "support rone arena api, donate, sponsor, crypto, bitcoin, ethereum, solana",
            "intro": support.INTRO,
            "links": support.LINKS,
            "wallets": support.WALLETS,
            "crypto_note": support.CRYPTO_NOTE,
        }
    )
    return templates.TemplateResponse(request, "root/support_page.html", context)


@router.get(path="/web", include_in_schema=False)
def web_home() -> RedirectResponse:
    return RedirectResponse(url="/web/user", status_code=307)


@router.get(path="/web/{group}", include_in_schema=False, response_class=HTMLResponse)
@page_cached
def web_group_page(request: Request, group: str) -> HTMLResponse:
    if group not in WEB_GROUPS:
        raise HTTPException(status_code=404, detail="Web group not found")

    operations = get_group_operations(request.app, group)
    context = _shared_context(request, current_group=group)
    context.update(
        {
            "title": f"{GROUP_META[group]['title']} Endpoints / Rone Arena API & Web",
            "web_title": f"{GROUP_META[group]['title']} Endpoints",
            "subtitle": GROUP_META[group]["description"],
            "seo_description": f"Browse and execute {GROUP_META[group]['title']} endpoints from the Rone Arena API & Web interface.",
            "seo_keywords": f"rone arena api, {group} endpoints, openapi web ui",
            "operations": operations,
            "sidebar_operations": operations,
            "selected_web_path": None,
        }
    )
    return templates.TemplateResponse(request, "web/group_page.html", context)


@router.get(path="/web/{group}/{endpoint_path:path}", include_in_schema=False, response_class=HTMLResponse)
@page_cached
def web_endpoint_page(request: Request, group: str, endpoint_path: str) -> HTMLResponse:
    if group not in WEB_GROUPS:
        raise HTTPException(status_code=404, detail="Web group not found")

    all_operations = get_group_operations(request.app, group)
    normalized_path = _normalize_path(f"/web/{group}/{endpoint_path}")
    matched_operations = [
        operation
        for operation in all_operations
        if _normalize_path(str(operation["web_path"])) == normalized_path
    ]

    if not matched_operations:
        raise HTTPException(status_code=404, detail="Web endpoint not found")

    context = _shared_context(request, current_group=group)
    operation_summary = str(matched_operations[0].get("summary") or "Endpoint").strip()
    group_title = str(GROUP_META[group]["title"]).strip()
    context.update(
        {
            "title": f"{operation_summary} / Rone Arena API",
            "web_title": operation_summary,
            "subtitle": f"{group_title} endpoint. Fill in the form, execute it, and inspect the response.",
            # Each endpoint's own description is the only text that is unique to its page.
            "seo_description": _first_sentence(str(matched_operations[0].get("description") or ""))
            or f"Execute and inspect a {group_title} endpoint from the Rone Arena API web interface.",
            "crumbs": [(f"{group_title} Endpoints", f"/web/{group}")],
            "seo_keywords": f"rone arena api endpoint, {group}, curl, readable response",
            "operations": matched_operations,
            "sidebar_operations": all_operations,
            "selected_web_path": normalized_path,
        }
    )
    return templates.TemplateResponse(request, "web/group_page.html", context)
