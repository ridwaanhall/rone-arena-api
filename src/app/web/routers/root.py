from __future__ import annotations

import hashlib
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.templating import Jinja2Templates
from markupsafe import escape

from app.core.config import (
    ALTERNATIVE_ENDPOINT_URL,
    ANALYTICS_HOST,
    API_STATUS_MESSAGES,
    DEBUG,
    DONATION_CURRENCY,
    DONATION_NOW,
    DONATION_PERIOD,
    DONATION_STAGES,
    DONATION_TARGET,
    IS_AVAILABLE,
    IS_HIGH_TRAFFIC,
    IS_MAINTENANCE,
    DATE_AVAILABLE,
    SERVICE_STATUS_KEY,
    PROJECT_VERSION,
    BASE_URL,
    API_URL,
    ORIGIN_KEY,
    PUBLIC_API_HOSTS,
    TWITTER_HANDLE,
)
from app.core.enums import LanguageEnum, LeagueEnum
from app.core.images import wsrv_url
from app.core.paths import PUBLIC_DIR
from app.services.esports.simulation import DEFAULT_ELIMINATED
from app.web.credits import ESPORTS_DATA_SOURCE, GAME_DATA_SOURCE
from app.web import seo
from app.web.guides import GUIDE_TOPICS, GUIDES, IMAGE_SIZES, find_guide
from app.web.openapi_catalog import GROUP_META, WEB_GROUPS, get_group_operations
from app.web.page_cache import page_cached
from app.web.patch_notes import PATCH_NOTES, SECTIONS
from app.web.releases import FEED_URL, releases
from app.core import sponsors, support
from app.web import permissions
from app.web.showcase import ENTRY_KEYS, RULES, SHOWCASE, SUBMIT_URL, format_entry, llm_prompt, with_playground_links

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


def absolute_url(path: str) -> str:
    return path if path.startswith(("http://", "https://")) else f"{SITE_ORIGIN}{path}"


def markdown_path(path: str) -> str:
    """The markdown twin of a web page (llmstxt.org convention): the URL plus `.md`."""
    return "/index.md" if path in ("", "/") else f"{path.rstrip('/')}.md"


def image_url(path: str) -> str:
    """Absolute, proxied URL of a site image shown on a page."""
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


# The leagues of the Esports pages, in the order they were added.
LEAGUES: dict[str, str] = {
    "id": "MPL Indonesia",
    "ph": "MPL Philippines",
    "my": "MPL Malaysia",
    "kh": "MPL Cambodia",
}

_MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")


def money(amount: int) -> str:
    return f"${amount:,}" if DONATION_CURRENCY == "USD" else f"{amount:,} {DONATION_CURRENCY}"


def donation() -> dict[str, object]:
    """The month's figures and the three stages. `next_*` is the first stage not yet covered (None once all are)."""
    stages, start = [], 0
    for amount, label in DONATION_STAGES:
        # The first stage is small; a floor of a fifth of the goal keeps its label on one line (2:5:4 with today's stages).
        width = max(amount - start, DONATION_STAGES[-1][0] // 5)
        stages.append({"amount": amount, "label": label, "text": money(amount), "width": width, "reached": DONATION_NOW >= amount})
        start = amount
    upcoming = next((stage for stage in stages if not stage["reached"]), None)
    reached = sum(stage["reached"] for stage in stages)
    return {
        "now": DONATION_NOW,
        "target": DONATION_TARGET,
        "period": DONATION_PERIOD,
        "now_text": money(DONATION_NOW),
        "target_text": money(DONATION_TARGET),
        "stages": stages,
        "reached": reached,
        "next": upcoming["amount"] if upcoming else None,
        "next_text": upcoming["text"] if upcoming else None,
    }


def long_date(value: str) -> str:
    """`2026-11-28` as `Nov 28, 2026`; anything else is returned unchanged."""
    try:
        day = datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        return value
    return f"{_MONTHS[day.month - 1][:3]} {day.day}, {day.year}"


def month_name(value: str) -> str:
    try:
        day = datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        return "Earlier"
    return f"{_MONTHS[day.month - 1]} {day.year}"


templates.env.filters["long_date"] = long_date
templates.env.filters["month_name"] = month_name


def _shared_context(request: Request, current_group: str | None = None) -> dict[str, Any]:
    return {
        "request": request,
        "group_meta": GROUP_META,
        "groups": WEB_GROUPS,
        "current_group": current_group,
        "group_counts": {group: len(get_group_operations(request.app, group)) for group in WEB_GROUPS},
        "current_year": datetime.now(UTC).year,
        "game_data_source": GAME_DATA_SOURCE,
        "esports_data_source": ESPORTS_DATA_SOURCE,
        "service_status": SERVICE_STATUS_KEY,
        "donation": donation(),
        "sponsor_places": sponsors.places(),
        "sponsor_tips": sponsors.open_tiers(),
        "leagues": LEAGUES,
        "endpoint_total": sum(len(get_group_operations(request.app, group)) for group in WEB_GROUPS),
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
        "api_hosts": [] if DEBUG or ORIGIN_KEY else PUBLIC_API_HOSTS,
        "is_analytics_host": bool(ANALYTICS_HOST) and (request.url.hostname or "").lower() == ANALYTICS_HOST.lower(),
        "site_name": SITE_NAME,
        "canonical_url": absolute_url(request.url.path),
        "markdown_url": markdown_path(request.url.path),
        "is_indexable": (request.url.hostname or "").lower() == CANONICAL_HOST,
        "og_type": "website",
        # Link-preview cards are served unproxied (see `share_image_url`); pages pick theirs by key (`seo.CARDS`).
        "share_image": share_image_url(seo.card_path("home")),
        "share_image_type": "image/png",
        "share_image_alt": seo.card_alt("home"),
        "share_image_width": seo.CARD_SIZE[0],
        "share_image_height": seo.CARD_SIZE[1],
        "structured_data": None,
        "twitter_handle": TWITTER_HANDLE,
        "crumbs": [],
        "repository_url": support.REPOSITORY_URL,
        "updates_channel_url": support.UPDATES["url"],
    }


def _operations_by_group(app) -> dict[str, list[dict[str, object]]]:
    return {group: get_group_operations(app, group) for group in WEB_GROUPS}


def _showcase_products(operations_by_group: dict[str, list[dict[str, object]]]) -> list[dict[str, object]]:
    web_paths = {
        (str(operation["method"]), str(operation["api_path"])): str(operation["web_path"])
        for operations in operations_by_group.values()
        for operation in operations
    }
    # An App partner's project carries the "Built with Rone Arena" badge while the sponsorship is current.
    return [{**product, "partner": sponsors.app_partner_for(product["name"]) is not None} for product in with_playground_links(web_paths)]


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


def _page(
    request: Request,
    template: str,
    *,
    title: str,
    web_title: str,
    description: str,
    keywords: str,
    current_group: str | None = None,
    status_code: int = 200,
    card: str = "home",
    schema: str = "",
    **extra: object,
) -> HTMLResponse:
    context = _shared_context(request, current_group=current_group)
    context.update(
        {
            "title": title,
            "web_title": web_title,
            "seo_description": description,
            "seo_keywords": keywords,
            "share_image": share_image_url(seo.card_path(card)),
            "share_image_alt": seo.card_alt(card),
            **extra,
        }
    )
    if schema:
        context["structured_data"] = seo.web_page(
            schema, base_url=BASE_URL, url=context["canonical_url"], name=web_title, description=description, **context.pop("schema_extra", {})
        )
    return templates.TemplateResponse(request, template, context, status_code=status_code)


@router.get(path="/", include_in_schema=False, response_class=HTMLResponse)
@page_cached
def landing_page(request: Request) -> HTMLResponse:
    if IS_AVAILABLE:
        return _page(
            request,
            "root/landing_page.html",
            title="Rone Arena API: Mobile Legends: Bang Bang game data as JSON",
            web_title="Home",
            description="Free REST API for Mobile Legends: Bang Bang game data: heroes, win rates, builds, counters, academy guides, MPL leagues and player records.",
            keywords="rone arena, mobile legends data, api docs, esports standings, analytics api",
            products=[product for product in _showcase_products(_operations_by_group(request.app)) if product["own"]],
            language_total=len(LanguageEnum),
        )
    if IS_MAINTENANCE:
        return _page(
            request,
            "root/landing_page.html",
            title="Under maintenance · Rone Arena",
            web_title="Under maintenance",
            description="Rone Arena API is temporarily unavailable while under maintenance.",
            keywords="rone arena api status, maintenance, service unavailable",
            status_code=503,
        )
    return _page(
        request,
        "root/landing_page.html",
        title="Service unavailable · Rone Arena",
        web_title="Service unavailable",
        description="Rone Arena API is temporarily unavailable due to high traffic.",
        keywords="rone arena api status, service unavailable, high traffic",
        status_code=503,
    )


@router.get(path="/showcase", include_in_schema=False, response_class=HTMLResponse, name="web.showcase")
@page_cached
def showcase_page(request: Request) -> HTMLResponse:
    return _page(
        request,
        "root/showcase_page.html",
        title="Showcase · Rone Arena",
        web_title="Showcase",
        description="Projects the community built on the Rone Arena API, with the endpoints behind each page. Add your own project with one issue.",
        keywords="rone arena api examples, arena academy, arena card, api integration example, showcase",
        card="showcase",
        schema="CollectionPage",
        schema_extra={"mainEntity": seo.item_list([(str(product["name"]), str(product["url"])) for product in SHOWCASE])},
        products=_showcase_products(_operations_by_group(request.app)),
        submit_url=SUBMIT_URL,
        entry_keys=ENTRY_KEYS,
        entry_example=format_entry(SHOWCASE[0]),
        rules=RULES,
        partner_tier=next(tier for tier in sponsors.TIERS if tier["key"] == "app-partner"),
        llm_prompt=llm_prompt(BASE_URL),
    )


@router.get(path="/permissions", include_in_schema=False, response_class=HTMLResponse, name="web.permissions")
@page_cached
def permissions_page(request: Request) -> HTMLResponse:
    return _page(
        request,
        "root/permissions_page.html",
        title="Permissions · Rone Arena",
        web_title="Permissions",
        description="Every written permission to use the Rone Arena API commercially: project, holder, use, User-Agent, dates and conditions.",
        keywords="rone arena api permission, commercial use, api license, user agent",
        card="showcase",
        schema="CollectionPage",
        permissions=[permissions.public_record(entry) for entry in permissions.PERMISSIONS],
        counts=permissions.counts(),
        statuses=permissions.STATUSES,
        conditions=permissions.CONDITIONS,
        needs_permission=permissions.NEEDS_PERMISSION,
        kinds=permissions.KINDS,
        not_allowed=permissions.NOT_ALLOWED,
        rules_start=permissions.RULES_START,
        request_email=permissions.REQUEST_EMAIL,
        example_email=permissions.EXAMPLE_EMAIL,
        example_user_agent=permissions.EXAMPLE_USER_AGENT,
    )


@router.get(path="/permissions.json", include_in_schema=False, name="web.permissions_json")
def permissions_json() -> JSONResponse:
    return JSONResponse(permissions.register(), headers={"Cache-Control": "public, max-age=300"})


@router.get(path="/esports", include_in_schema=False, response_class=HTMLResponse, name="web.esports")
@page_cached
def esports_page(request: Request) -> HTMLResponse:
    # The same content as /esports/id, which is the address search engines should keep.
    return _league_page(request, "id", card="esports", canonical_url=absolute_url("/esports/id"))


@router.get(path="/esports/simulator", include_in_schema=False, response_class=HTMLResponse, name="web.standings")
@page_cached
def standings_page(request: Request) -> HTMLResponse:
    return _page(
        request,
        "root/standings_page.html",
        title="Standings simulator · Esports · Rone Arena",
        web_title="Standings simulator",
        description="Change match results and watch the Indonesian, Philippine, Malaysian or Cambodian table, playoff line and eliminations move.",
        keywords="standings simulator, league standings calculator, mpl standings, playoff race, tiebreaker, rone arena api",
        card="simulator",
        schema="WebPage",
        crumbs=[("Esports", "/esports")],
        league=None,
    )


@router.get(path="/esports/{league}", include_in_schema=False, response_class=HTMLResponse, name="web.esports.league")
@page_cached
def esports_league_page(request: Request, league: str) -> HTMLResponse:
    if league not in LEAGUES:
        raise HTTPException(status_code=404, detail="League not found")
    return _league_page(request, league)


def _league_page(request: Request, league: str, card: str = "", **extra: object) -> HTMLResponse:
    name = LEAGUES[league]
    return _page(
        request,
        "root/esports_page.html",
        title=f"{name} standings and matches · Rone Arena",
        web_title=name,
        description=f"{name} regular season standings and this week's matches, read from the league's official site.",
        keywords=f"{name.lower()} standings, {name.lower()} schedule, rone arena api esports",
        crumbs=[("Esports", "/esports")] if request.url.path != "/esports" else [],
        league=league,
        league_name=name,
        playoff_cut=DEFAULT_ELIMINATED[LeagueEnum(league)],
        card=card or f"esports-{league}",
        schema="WebPage",
        **extra,
    )


@router.get(path="/whats-new", include_in_schema=False, response_class=HTMLResponse, name="web.whats_new")
def whats_new_page(request: Request) -> HTMLResponse:
    # Not page_cached: releases() keeps its own hourly copy, and a cached page would never refresh.
    return _page(
        request,
        "root/whats_new_page.html",
        title="What's new · Rone Arena",
        web_title="What's new",
        description="What is new, improved, fixed and removed in each Rone Arena release, in plain words, synced with GitHub Releases.",
        keywords="rone arena api changelog, release notes, what is new",
        card="whats-new",
        schema="CollectionPage",
        releases=releases(),
        sections=SECTIONS,
        feed_url=FEED_URL,
    )


@router.get(path="/guides", include_in_schema=False, response_class=HTMLResponse, name="web.guides")
@page_cached
def guides_page(request: Request) -> HTMLResponse:
    return _page(
        request,
        "root/guides_page.html",
        title="Guides · Rone Arena",
        web_title="Guides",
        description="Step by step guides with marked pictures: the docs pages, Swagger, hosts, heroes, esports, signing in and AI agents.",
        keywords="rone arena api guide, tutorial, swagger, how to use, mobile legends data api",
        card="guides",
        schema="CollectionPage",
        schema_extra={"mainEntity": seo.item_list([(guide["title"], absolute_url(f"/guides/{guide['slug']}")) for guide in GUIDES])},
        topics=GUIDE_TOPICS,
        guides=GUIDES,
    )


@router.get(path="/guides/{slug}", include_in_schema=False, response_class=HTMLResponse, name="web.guide")
@page_cached
def guide_page(request: Request, slug: str) -> HTMLResponse:
    guide = find_guide(slug)
    if guide is None:
        raise HTTPException(status_code=404, detail="Guide not found")
    position = GUIDES.index(guide)
    return _page(
        request,
        "root/guide_page.html",
        title=f"{guide['title']} · Guides · Rone Arena",
        web_title=guide["title"],
        description=guide["summary"],
        keywords="rone arena api guide, tutorial, how to",
        card=f"guide-{slug}",
        image_sizes=IMAGE_SIZES,
        structured_data=seo.article(
            base_url=BASE_URL,
            url=absolute_url(f"/guides/{slug}"),
            headline=guide["title"],
            description=guide["summary"],
            modified=guide["updated"],
            images=[share_image_url(seo.card_path(f"guide-{slug}"))]
            + [share_image_url(f"/images/guides/{step['image']}.png") for step in guide["steps"] if step["image"]],
        ),
        crumbs=[("Guides", "/guides")],
        guide=guide,
        next_guide=GUIDES[(position + 1) % len(GUIDES)],
        og_type="article",
    )


@router.get(path="/buckme", include_in_schema=False, response_class=HTMLResponse, name="web.support")
@page_cached
def support_page(request: Request) -> HTMLResponse:
    wall = sponsors.wall()
    return _page(
        request,
        "root/support_page.html",
        title="Support · Rone Arena",
        web_title="Support",
        description="Sponsor Rone Arena API and Arena Academy: tiers from $5 a month, the current sponsors and the open places.",
        keywords="support rone arena api, sponsor, sponsorship tiers, github sponsors, buy me a coffee, saweria, sociabuzz",
        card="support",
        schema="WebPage",
        intro=support.INTRO,
        funding=support.FUNDING,
        where=support.WHERE,
        usd_links=support.usd_links(),
        rupiah_links=support.rupiah_links(),
        wall=wall,
        has_sponsors=any(tier["sponsors"] for tier in wall),
        tiers=list(reversed(wall)),
        both_sites=sponsors.BOTH_SITES,
        rupiah_simple=sponsors.RUPIAH_SIMPLE,
        jisdor_url=sponsors.JISDOR_URL,
        rules=sponsors.RULES,
        sponsor_email=sponsors.EMAIL,
    )


@router.get(path="/docs", include_in_schema=False, response_class=HTMLResponse, name="web.docs")
@page_cached
def docs_home_page(request: Request) -> HTMLResponse:
    return _page(
        request,
        "web/docs_home.html",
        title="Docs · Rone Arena",
        web_title="Docs",
        description="Every Rone Arena endpoint with a working request form, plus Swagger UI, ReDoc and the OpenAPI schema.",
        keywords="rone arena api docs, endpoints, swagger, openapi",
        card="docs",
        schema="CollectionPage",
        schema_extra={"mainEntity": seo.item_list([(str(GROUP_META[group]["title"]), absolute_url(f"/docs/{group}")) for group in WEB_GROUPS])},
    )


@router.get(path="/search-index.json", include_in_schema=False, name="web.search_index")
@page_cached
def search_index(request: Request) -> JSONResponse:
    """What the search box looks through: loaded the first time it opens."""
    return JSONResponse(
        [
            {"method": op["method"], "path": op["api_path"], "name": op["summary"], "group": GROUP_META[group]["title"], "url": op["web_path"]}
            for group, operations in _operations_by_group(request.app).items()
            for op in operations
        ],
        headers={"Cache-Control": "public, max-age=300"},
    )


@router.get(path="/docs/{group}", include_in_schema=False, response_class=HTMLResponse)
@page_cached
def web_group_page(request: Request, group: str) -> HTMLResponse:
    if group not in WEB_GROUPS:
        raise HTTPException(status_code=404, detail="Web group not found")

    operations = get_group_operations(request.app, group)
    title = str(GROUP_META[group]["title"])
    return _page(
        request,
        "web/group_page.html",
        current_group=group,
        title=f"{title} · Docs · Rone Arena",
        web_title=f"{title} endpoints",
        description=f"Browse and send {title} requests to the Rone Arena API, with readable answers and copyable code.",
        keywords=f"rone arena api, {group} endpoints, openapi web ui",
        card=f"docs-{group}",
        schema="CollectionPage",
        schema_extra={"mainEntity": seo.item_list([(str(op["summary"]), absolute_url(str(op["web_path"]))) for op in operations])},
        crumbs=[("Docs", "/docs")],
        subtitle=GROUP_META[group]["description"],
        operations=operations,
        sidebar_operations=operations,
        selected_web_path=None,
    )


@router.get(path="/docs/{group}/{endpoint_path:path}", include_in_schema=False, response_class=HTMLResponse)
@page_cached
def web_endpoint_page(request: Request, group: str, endpoint_path: str) -> HTMLResponse:
    if group not in WEB_GROUPS:
        raise HTTPException(status_code=404, detail="Web group not found")

    all_operations = get_group_operations(request.app, group)
    normalized_path = _normalize_path(f"/docs/{group}/{endpoint_path}")
    matched_operations = [
        operation
        for operation in all_operations
        if _normalize_path(str(operation["web_path"])) == normalized_path
    ]

    if not matched_operations:
        raise HTTPException(status_code=404, detail="Web endpoint not found")

    operation_summary = str(matched_operations[0].get("summary") or "Endpoint").strip()
    group_title = str(GROUP_META[group]["title"]).strip()
    # The group is part of the title: several names ("Hero counters") exist in two groups.
    title = f"{operation_summary} · {group_title} API · Rone Arena"
    return _page(
        request,
        "web/group_page.html",
        current_group=group,
        title=title,
        web_title=operation_summary,
        # Each endpoint's own description is the only text that is unique to its page.
        description=_first_sentence(str(matched_operations[0].get("description") or ""))
        or f"Send and inspect a {group_title} request from the Rone Arena API docs.",
        keywords=f"rone arena api endpoint, {group}, curl, readable response",
        card=f"docs-{group}",
        schema="APIReference",
        crumbs=[("Docs", "/docs"), (f"{group_title} endpoints", f"/docs/{group}")],
        subtitle=f"{group_title} endpoint. Fill in the form, send it, and read the answer.",
        operations=matched_operations,
        sidebar_operations=all_operations,
        selected_web_path=normalized_path,
    )


@router.get(path="/sitemap.xml", include_in_schema=False, name="web.sitemap")
def sitemap(request: Request) -> Response:
    """Every indexable page."""
    latest_release = str(PATCH_NOTES[0]["date"])
    urls: list[tuple[str, str | None]] = [
        ("/", latest_release),
        ("/docs", None),
        *[(f"/esports/{league}", None) for league in LEAGUES],
        ("/esports/simulator", None),
        ("/guides", None),
        *[(f"/guides/{guide['slug']}", str(guide["updated"])) for guide in GUIDES],
        ("/showcase", None),
        ("/permissions", None),
        ("/whats-new", latest_release),
        ("/buckme", None),
    ]
    for group in WEB_GROUPS:
        urls.append((f"/docs/{group}", None))
        urls += [(str(operation["web_path"]), None) for operation in get_group_operations(request.app, group)]

    seen: set[str] = set()
    pictures = {f"/guides/{guide['slug']}": [step["image"] for step in guide["steps"] if step["image"]] for guide in GUIDES}
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:image="http://www.google.com/schemas/sitemap-image/1.1">',
    ]
    for path, lastmod in urls:
        if path in seen:
            continue
        seen.add(path)
        entry = f"<url><loc>{escape(absolute_url(path))}</loc>"
        entry += f"<lastmod>{escape(lastmod or latest_release)}</lastmod>"
        for image in pictures.get(path, []):
            entry += f"<image:image><image:loc>{escape(absolute_url(f'/images/guides/{image}.png'))}</image:loc></image:image>"
        lines.append(entry + "</url>")
    lines.append("</urlset>")
    return Response("\n".join(lines), media_type="application/xml")
