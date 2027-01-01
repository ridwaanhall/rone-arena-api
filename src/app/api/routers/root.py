from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter
from fastapi.responses import PlainTextResponse

from app.core.config import (
    API_BASE_URL,
    API_STATUS_MESSAGES,
    PROJECT_VERSION,
    DONATION_CURRENCY,
    DONATION_MIN,
    DONATION_NOW,
    DONATION_PERIOD,
    DONATION_SINCE,
    DONATION_STAGES,
    DONATION_TARGET,
    DOCS_BASE_URL,
    IS_AVAILABLE,
    SERVICE_STATUS_KEY,
    MAINTENANCE_INFO_URL,
    SUPPORT_DETAILS,
    SUPPORT_STATUS_MESSAGES,
    BASE_URL,
)


from app.core import support

from fastapi.routing import APIRoute
from fastapi import Request

router = APIRouter(tags=["root"])


def get_available_endpoints(app, include_methods: set[str] | None = None) -> list[dict]:
    endpoints: list[dict] = []
    internal_paths = {
        "/openapi.json",
        "/docs",
        "/redoc",
        "/api/openapi.json",
        "/api/docs",
        "/api/redoc",
        "/static",
    }
    for route in app.routes:
        if not isinstance(route, APIRoute):
            continue
        methods = set(route.methods or ())
        if include_methods and not (methods & include_methods):
            continue
        if route.path in internal_paths:
            continue
        endpoints.append({
            "path": route.path,
            "methods": list(methods),
            "name": route.name,
            "summary": getattr(route, "summary", None),
            "include_in_schema": getattr(route, "include_in_schema", True),
        })
    return endpoints


@router.get(
    path="/api",
    summary="API Index and Status",
    include_in_schema=False,
    description=(
        "Provides API metadata, current status, and available endpoints.\n\n"
        "No parameters.\n\n"
        "The response includes API metadata and operational details:\n"
        "- **code**: Response code (e.g., 200).\n"
        "- **status**: Operational status (e.g., 'success').\n"
        "- **message**: Status message.\n"
        "- **timestamp**: Current server timestamp.\n"
        "- **meta**:\n"
        "    - **version**: API version (e.g., '3.1.0').\n"
        "    - **author**: API author.\n"
        "    - **base_url**: Base API URL.\n"
        "    - **support**: Support and donation details:\n"
        "        - **status**: Availability status.\n"
        "        - **donation_min**: Minimum donation amount.\n"
        "        - **donation_now**: Current donation progress.\n"
        "        - **donation_target**: Donation target (the last of the three stages).\n"
        "        - **donation_stages**: The goal's stages, filled in order: services, maintainer, RoneAI projects.\n"
        "        - **donation_currency**: Currency used.\n"
        "        - **donation_links**: Links for support (Buy Me a Coffee, GitHub Sponsors).\n"
        "        - **message**: Support message.\n"
        "- **endpoints**: List of available API endpoints (e.g., `/api/hero-list`, `/api/academy/heroes/{hero_identifier}/stats`).\n"
        "- **links**:\n"
        "    - **api_url**: Base API URL.\n"
        "    - **docs**: Documentation link.\n\n"
        "This endpoint is useful for:\n"
        "- Checking API operational status.\n"
        "- Retrieving metadata such as version and author.\n"
        "- Discovering available endpoints.\n"
        "- Accessing support and donation information.\n"
        "- Linking to API documentation."
    ),
)
async def api_index(request: Request) -> dict:
    from fastapi import FastAPI
    app: FastAPI = request.app
    status_key = SERVICE_STATUS_KEY
    status_info = API_STATUS_MESSAGES[status_key]
    timestamp = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    base_api_url = API_BASE_URL.rstrip("/")
    docs_url = DOCS_BASE_URL.rstrip("/")


    always_available: set[str] = {"/", "/api", "/docs", "/api/docs", "/robots.txt"}
    endpoints = get_available_endpoints(app, include_methods={"GET", "POST"})
    if IS_AVAILABLE:
        available_endpoints: list[str] = [
            ep["path"] for ep in endpoints if ep["include_in_schema"]
        ]
    else:
        available_endpoints: list[str] = [ep["path"] for ep in endpoints if ep["path"] in always_available]

    return {
        "code": 200,
        "status": "success",
        "message": "Request processed successfully",
        "timestamp": timestamp,
        "meta": {
            "version": PROJECT_VERSION,
            "author": "ridwaanhall",
            "base_url": base_api_url,
            "support": {
                "status": status_info["status"],
                "donation_min": DONATION_MIN,
                "donation_now": DONATION_NOW,
                "donation_target": DONATION_TARGET,
                "donation_stages": [{"amount": amount, "label": label} for amount, label in DONATION_STAGES],
                "donation_currency": DONATION_CURRENCY,
                "donation_period": DONATION_PERIOD,
                "donation_since": DONATION_SINCE,
                "donation_links": {
                    "buymeacoffee": SUPPORT_DETAILS["buymeacoffee"],
                    "github_sponsors": SUPPORT_DETAILS["github_sponsors"],
                },
                # Every link, the tiers, the sponsors and the whole goal: GET /api/buckme.
                "details": f"{base_api_url}/buckme",
                "message": SUPPORT_STATUS_MESSAGES[status_key],
            },
        },
        "endpoints": available_endpoints,
        "links": {
            "api_url": base_api_url if IS_AVAILABLE else MAINTENANCE_INFO_URL,
            "docs": docs_url,
            "terms": "https://github.com/ridwaanhall/rone-arena-api/blob/main/HOSTED_API_TERMS.md",
        },
    }


@router.get(
    path="/api/buckme",
    name="api.support",
    summary="Ways to support the project",
    include_in_schema=False,
    description=(
        "The goal and its stages, the sponsor links, the tiers and the current sponsors, in one answer. "
        "Rone Arena's `/buckme` page and Arena Academy's both read this data, so it is kept in one place "
        "(`app/core/support.py`, `app/core/sponsors.py` and the `DONATION_*` settings). It stays available in maintenance."
    ),
)
async def api_support() -> dict:
    return {"code": 200, "status": "success", "message": "Request processed successfully", "data": support.payload()}


@router.get(
    path="/robots.txt",
    summary="Robots.txt for Web Crawlers",
    include_in_schema=False,
    description=(
        "Provides instructions for web crawlers and bots accessing the API. "
        "The response defines rules for user-agents, allowed/disallowed paths, "
        "and includes references to the host information. "
        "This helps search engines and automated crawlers understand how to index "
        "and interact with the API resources."
    ),
)
def robots_txt() -> PlainTextResponse:
    host_url = BASE_URL.rstrip("/")
    # JSON endpoints cost an upstream call per hit and are not pages; the docs and the schema
    # (which /llms.txt points agents at) are.
    content = "\n".join(
        [
            "User-agent: *",
            "Allow: /",
            "Allow: /api/docs",
            "Allow: /api/openapi.json",
            "Disallow: /api/",
            "",
            f"Sitemap: {host_url}/sitemap.xml",
        ]
    )
    return PlainTextResponse(content=content)
