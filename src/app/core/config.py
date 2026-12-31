from __future__ import annotations

import os
import sys
from typing import Callable, TypeVar
from urllib.parse import urlsplit

if sys.platform == "emscripten":
    # Cloudflare Python Workers: vars and secrets live on the Worker's env binding,
    # not in os.environ.
    from workers import env as _platform_env
else:
    _platform_env = None
    try:
        from dotenv import load_dotenv
    except ImportError:
        pass
    else:
        load_dotenv()

T = TypeVar("T")


def _raw_env(key: str) -> str | None:
    value = os.getenv(key)
    if value is None and _platform_env is not None:
        value = getattr(_platform_env, key, None)
    return None if value is None else str(value)


def _env_cast(key: str, caster: Callable[[str], T], default: T | None = None) -> T:
    value = _raw_env(key)
    if value is None:
        if default is None:
            raise RuntimeError(f"Missing required environment variable: {key}")
        return default
    try:
        return caster(value)
    except (TypeError, ValueError) as exc:
        raise RuntimeError(f"Invalid value for environment variable {key}: {value!r}") from exc


def _to_bool(value: str) -> bool:
    normalized = value.strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    raise ValueError("Expected boolean string")


def env_str(key: str, default: str | None = None) -> str:
    return _env_cast(key, str, default)


def env_bool(key: str, default: bool) -> bool:
    return _env_cast(key, _to_bool, default)


def env_int(key: str, default: int) -> int:
    return _env_cast(key, int, default)


# =========================
# Debugging
# =========================
DEBUG: bool = env_bool("DEBUG", default=False)

# =========================
# Availability Settings
# =========================
# Release version, shown in the OpenAPI schema, /api metadata, and the web UI.
# Hardcoded on purpose: a release is a code change, so the version lives with
# the code instead of drifting per deployment. Keep pyproject.toml in sync.
PROJECT_VERSION: str = "1.16.6"

# Two independent reasons the service may be restricted.
#   IS_MAINTENANCE  - the service is being worked on; no alternative host to
#                     send callers to, and the home page explains the outage.
#   IS_HIGH_TRAFFIC - this host is shedding load; callers are pointed at the
#                     high-volume host instead.
# Maintenance wins when both are set, since it is the more fundamental state.
IS_MAINTENANCE: bool = env_bool("IS_MAINTENANCE", default=False)
IS_HIGH_TRAFFIC: bool = env_bool("IS_HIGH_TRAFFIC", default=False)

# Derived: the service only serves normally when neither restriction applies.
IS_AVAILABLE: bool = not (IS_MAINTENANCE or IS_HIGH_TRAFFIC)

# Which entry of API_STATUS_MESSAGES / SUPPORT_STATUS_MESSAGES applies.
SERVICE_STATUS_KEY: str = (
    "maintenance" if IS_MAINTENANCE else "limited" if IS_HIGH_TRAFFIC else "available"
)

# May a request call the game's server for a player's own account? Off by default: the player endpoints
# (/api/user) then stay in place and answer 503 USER_ENDPOINT_NOT_AVAILABLE without calling anything.
USE_GAME_SERVER: bool = env_bool("USE_GAME_SERVER", default=False)

# Shared with the public Worker (`edge/`). Empty: this host answers everyone. Set: data calls without it are sent to the
# public address, so nobody can go round the API keys (`core/origin_lock.py`).
ORIGIN_KEY: str = env_str("ORIGIN_KEY", default="")

DATE_AVAILABLE: str = env_str("DATE_AVAILABLE", default="Sep 15, 2026")
# The FastAPI Cloud deployment of this same app, the site's default base URL. Named in 503 bodies
# as the alternative host; the website's scripts reach it through `PUBLIC_API_HOSTS` below.
ALTERNATIVE_ENDPOINT_URL: str = env_str(
    "ALTERNATIVE_ENDPOINT_URL",
    default="https://arena.fastapicloud.dev",
)

# Cloudflare's rate limiting rule on arena.rone.dev (set in the dashboard, not in code): this many requests
# per window per IP on /api/ paths, answered with a plain 429 above it. Named by the guide, llms.txt and
# HOSTED_API_TERMS.md; change them together when the rule changes.
# Lowered from the normal 50 on 31 Dec 2026, after the game's server blocked us on 30 Dec. It returns to
# EDGE_RATE_LIMIT_NORMAL once 3 months have passed without a block.
EDGE_RATE_LIMIT_REQUESTS: int = 25
EDGE_RATE_LIMIT_NORMAL: int = 50
EDGE_RATE_LIMIT_SECONDS: int = 10

# =========================
# Support & Donation Details
# =========================
# The one place the donation numbers live: the support bar, /buckme, /api, /api/buckme and llms.txt
# all read these, and Arena Academy reads them through /api and /api/buckme. The goal restarts each
# period: set DONATION_NOW back to 0 and DONATION_SINCE to the period's first day.
# The goal has three stages, filled in order: the services first, then the maintainer, then savings for
# RoneAI projects. Each amount is the running total that covers it; the last one is DONATION_TARGET.
DONATION_STAGES: tuple[tuple[int, str], ...] = ((100, "Services"), (600, "Maintainer"), (1000, "RoneAI projects"))
DONATION_CURRENCY: str = env_str("DONATION_CURRENCY", default="USD")
DONATION_MIN: int = env_int("DONATION_MIN", default=5)
DONATION_NOW: int = env_int("DONATION_NOW", default=0)
DONATION_TARGET: int = DONATION_STAGES[-1][0]
DONATION_PERIOD: str = env_str("DONATION_PERIOD", default="month")
DONATION_SINCE: str = env_str("DONATION_SINCE", default="2027-01-01")

SUPPORT_DETAILS: dict[str, str] = {
    "support_message": (
        f"Rone Arena is free to use, funded by the community. Sponsor from ${DONATION_MIN} {DONATION_CURRENCY} "
        f"(goal: ${DONATION_TARGET} {DONATION_CURRENCY} per {DONATION_PERIOD}): "
        "money pays the services first, then the maintainer, and the rest is saved for RoneAI projects."
    ),
    "github_sponsors": "https://github.com/sponsors/ridwaanhall",
    "buymeacoffee": "https://buymeacoffee.com/ridwaanhall/membership",
    "donation_link": "https://buymeacoffee.com/ridwaanhall/membership",
}

# =========================
# API Status Messages
# =========================
API_STATUS_MESSAGES: dict[str, dict[str, str | list[str]]] = {
    "maintenance": {
        "status": "maintenance",
        "message": (
            "Service is temporarily unavailable while the API is under maintenance. "
            "Endpoints will return once the work is complete."
        ),
        "available_endpoints": ["/"],
    },
    "limited": {
        "status": "limited",
        "message": "Service is temporarily unavailable due to high traffic. Please use the alternative endpoint.",
        "available_endpoints": ["/"],
        "alternative_endpoint": ALTERNATIVE_ENDPOINT_URL,
    },
    "available": {
        "status": "available",
        "message": "All API endpoints are fully operational.",
        "available_endpoints": ["All endpoints"],
    },
}

SUPPORT_STATUS_MESSAGES: dict[str, str] = {
    "maintenance": env_str(
        "SUPPORT_MESSAGE_MAINTENANCE",
        default="The API is under maintenance. Support pays for the services that keep it running.",
    ),
    "limited": env_str(
        "SUPPORT_MESSAGE_LIMITED",
        default="The API is limited because of high traffic. Support pays for the services that keep it running.",
    ),
    "available": env_str(
        "SUPPORT_MESSAGE_AVAILABLE",
        default="All API endpoints are fully operational. Support pays for the services that keep it running.",
    ),
}

MAINTENANCE_INFO_URL: str = env_str(
    "MAINTENANCE_INFO_URL",
    default="https://ridwaanhall.com/blog/how-usage-monitoring-sustains-mlbb-stats-and-api-pddikti/",
)

# =========================
# URLs & Endpoints & SEO
# =========================
BASE_URL: str = env_str("BASE_URL", default="https://arena.rone.dev/")

API_BASE_URL: str = env_str("API_BASE_URL", default=f"{BASE_URL}api/")
DOCS_BASE_URL: str = env_str("DOCS_BASE_URL", default=f"{BASE_URL}docs")

# The single API base the web playground calls. Local runs talk to the dev
# server; every other deployment follows BASE_URL, so the playground always
# targets the host the project is actually served from.
LOCAL_BASE_URL: str = "http://127.0.0.1:8000"
API_URL: str = f"{LOCAL_BASE_URL if DEBUG else BASE_URL.rstrip('/')}/api/"

# The two public deployments of this same app, offered as the base URL switch (the first is
# selected by default): (key, label, API base). Labels and keys are shown to visitors, so they
# name a role, never the hosting provider.
PUBLIC_API_HOSTS: tuple[tuple[str, str, str], ...] = (
    ("primary", "Primary", f"{ALTERNATIVE_ENDPOINT_URL.rstrip('/')}/api"),
    ("mirror", "Mirror", f"{BASE_URL.rstrip('/')}/api"),
)

# Analytics only fires on the canonical host, so preview deployments never
# pollute the stats. Empty in DEBUG so local runs never emit analytics hits.
ANALYTICS_HOST: str = env_str(
    "ANALYTICS_HOST",
    default="" if DEBUG else (urlsplit(BASE_URL).hostname or ""),
)

# Shown as the Twitter/X account of link previews; leave empty to omit it.
TWITTER_HANDLE: str = env_str("TWITTER_HANDLE", default="@ridwaanhall")

LIVECHAT_LINK: str = env_str("LIVECHAT_LINK", default="https://ridwaanhall.com/guestbook/")
CONTACT_FORM_LINK: str = env_str("CONTACT_FORM_LINK", default="https://ridwaanhall.com/contact/")

# =========================
# Images
# =========================
# Route every image URL (API responses, OpenAPI examples and web pages) through the
# wsrv.nl image proxy. Set to false to hand out the original upstream URLs.
USE_WSRV: bool = env_bool("USE_WSRV", default=True)

# =========================
# Security & Access Keys
# =========================
SECRET_KEY: str = env_str("SECRET_KEY")
# Upstream addresses for the hero, academy and user data. Optional so a deployment without
# them (a pull request preview) still starts; the endpoints that need one answer 503 NOT_CONFIGURED.
RONE_DEV_ACCESS_KEY: str = env_str("RONE_DEV_ACCESS_KEY", default="")
RONE_DEV_ACCESS_KEY_V2: str = env_str("RONE_DEV_ACCESS_KEY_V2", default="")


def require_access_key(value: str, name: str) -> str:
    """``value`` if the access key is configured, otherwise a 503 that says which one is missing."""
    if not value:
        from app.core.exceptions import AppError

        raise AppError(
            status_code=503,
            code="NOT_CONFIGURED",
            message=f"This deployment has no {name} set, so this endpoint is not available here.",
        )
    return value
