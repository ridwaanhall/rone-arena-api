"""Sponsor tiers and the one list of sponsors, shared by both Arena sites.

`GET /api/buckme` serves it (`sponsors` and `tiers` in `support.payload()`), the `/buckme` page and the
showcase read it here, and Arena Academy reads the API answer, so a sponsor is added once, in `SPONSORS`.

Rules (kept by the tests):
- Sponsors show on the websites only: never in a game-data answer or header, in `llms.txt` or
  `llms-full.txt`, or on a page twin other than `/buckme.md`.
- A sponsor whose period is over (`until` is past) or has not started is hidden everywhere.
- Logo tiers hold a fixed number of places (`places`); the others are unlimited.
- Logos are stored on our own site, under `public/images/sponsors/`: `logo` in full colour for `/buckme`,
  `logo_mono` in one colour (drawn in the text colour) for every other place (the home page shows the Title name and the Gold row; open places show a sample brand).
- One price covers Rone Arena API and Arena Academy. App partner is for apps built on the API.

To add a sponsor, after the email and the payment are checked:

    {"name": "Example", "url": "https://example.com", "tier": "silver", "since": "2027-01-01",
     "until": "2027-01-31", "logo": "/images/sponsors/example.svg", "logo_mono": "/images/sponsors/example-mono.svg"}

`until` is the last paid day. App partners may add `"showcase": "<name in web/showcase.py>"` for the badge.
Private sponsors are not listed at all.
"""

from __future__ import annotations

import re
from datetime import UTC, date, datetime
from typing import Any

# Cheapest first. `places` is None for an unlimited tier; `logo` says whether the tier shows a logo.
TIERS: list[dict[str, Any]] = [
    {"key": "supporter", "name": "Supporter", "monthly": 5, "yearly": 50, "places": None, "logo": False, "perk": "Your name on the support page"},
    {"key": "backer", "name": "Backer", "monthly": 15, "yearly": 150, "places": None, "logo": False, "perk": "Your name and link on the support page"},
    {"key": "app-partner", "name": "App partner", "monthly": 20, "yearly": 200, "places": None, "logo": False, "perk": "Your app's name and link on the support page, plus a badge in the API showcase"},
    {"key": "bronze", "name": "Bronze", "monthly": 45, "yearly": 450, "places": 10, "logo": True, "perk": "Your small logo and link on the support page"},
    {"key": "silver", "name": "Silver", "monthly": 110, "yearly": 1100, "places": 5, "logo": True, "perk": "A larger logo, plus the footer of both sites and the API docs"},
    {"key": "gold", "name": "Gold", "monthly": 220, "yearly": 2200, "places": 3, "logo": True, "perk": "Everything in Silver, plus your logo on both home pages"},
    {"key": "title", "name": "Title", "monthly": 450, "yearly": 4500, "places": 1, "logo": True, "perk": "Everything in Gold, plus your name under the heading of both home pages and the API docs"},
]
TIER_KEYS: tuple[str, ...] = tuple(tier["key"] for tier in TIERS)

# Where each tier shows outside /buckme, for the "Where else your logo shows" previews.
PLACES_ELSEWHERE: list[dict[str, str]] = [
    {"tiers": "Title", "where": "Under the heading of both home pages and the API docs."},
    {"tiers": "Gold and Title", "where": "A row on both home pages."},
    {"tiers": "Silver, Gold and Title", "where": "The footer of every page on both sites, and the API docs."},
]

BOTH_SITES = "One price covers both sites: Rone Arena API and Arena Academy."
EMAIL = "hello@rone.dev"
RUPIAH_NOTE = "Multiply the price by Bank Indonesia's JISDOR rate on the day you pay, rounded up to Rp 1.000. One payment covers one month."
JISDOR_URL = "https://www.bi.go.id/id/statistik/informasi-kurs/jisdor/default.aspx"
RULES: list[tuple[str, str]] = [
    ("Logo tiers: email first.", f"Write to {EMAIL} before you pay. We answer within 3 business days."),
    ("No extra access.", "Sponsors get the same limits, support and say as everyone else."),
    ("Not accepted:", "cheats, boosting, account trading, gambling and crypto tokens."),
    ("Refunds.", "If we cannot accept a sponsorship, we return your payment minus the platform's fees."),
]

# The sponsors. Empty until the first one joins.
SPONSORS: list[dict[str, str]] = []

_DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_LOGO = re.compile(r"^/images/sponsors/[a-z0-9][a-z0-9-]*\.(svg|png|webp)$")


def _day(value: str) -> date:
    return datetime.strptime(value, "%Y-%m-%d").date()


def check(sponsor: dict[str, str]) -> list[str]:
    """What is wrong with one entry; empty when it may be shown."""
    problems = []
    if not sponsor.get("name", "").strip():
        problems.append("name is empty")
    if sponsor.get("tier") not in TIER_KEYS:
        problems.append(f"tier must be one of {', '.join(TIER_KEYS)}")
    for key in ("since", "until"):
        if not _DAY.match(sponsor.get(key, "")):
            problems.append(f"{key} must be YYYY-MM-DD")
    url = sponsor.get("url")
    if url is not None and not url.startswith("https://"):
        problems.append("url must start with https://")
    tier = next((t for t in TIERS if t["key"] == sponsor.get("tier")), None)
    if tier and tier["logo"]:
        for key in ("logo", "logo_mono"):
            if not _LOGO.match(sponsor.get(key, "")):
                problems.append(f"{key} must be a file under /images/sponsors/")
    return problems


def today() -> date:
    return datetime.now(UTC).date()


def active(on: date | None = None, sponsors: list[dict[str, str]] | None = None) -> list[dict[str, str]]:
    """Sponsors whose paid period covers `on` (today by default), in the order they joined."""
    on = on or today()
    rows = SPONSORS if sponsors is None else sponsors
    current = [s for s in rows if not check(s) and _day(s["since"]) <= on <= _day(s["until"])]
    return sorted(current, key=lambda s: s["since"])


def wall(on: date | None = None, sponsors: list[dict[str, str]] | None = None) -> list[dict[str, Any]]:
    """Every tier, largest first, with its current sponsors and, for logo tiers, its open places."""
    current = active(on, sponsors)
    rows = []
    for tier in reversed(TIERS):
        members = [_public(s) for s in current if s["tier"] == tier["key"]]
        # A tier never shows more sponsors than it has places, even if the list is wrong.
        if tier["places"] is not None:
            members = members[: tier["places"]]
        rows.append(
            {
                **tier,
                "sponsors": members,
                "open": None if tier["places"] is None else tier["places"] - len(members),
            }
        )
    return rows


def home(on: date | None = None) -> dict[str, Any]:
    """What both home pages show: the Title sponsor under the heading and the Gold row, open places included.

    An open place is drawn as a sample brand that leads to the tiers, so visitors see where a sponsor would go.
    """
    rows = {tier["key"]: tier for tier in wall(on)}
    title, gold = rows["title"], rows["gold"]
    return {
        "title": title["sponsors"][0] if title["sponsors"] else None,
        "title_tier": title,
        "gold": gold["sponsors"],
        "gold_open": gold["open"],
        "gold_tier": gold,
    }


def has_sponsors(on: date | None = None) -> bool:
    return bool(active(on))


def app_partner_for(showcase_name: str, on: date | None = None) -> dict[str, str] | None:
    """The App partner sponsorship of a showcase project, if it is current."""
    return next((s for s in active(on) if s["tier"] == "app-partner" and s.get("showcase") == showcase_name), None)


def _public(sponsor: dict[str, str]) -> dict[str, str | None]:
    return {
        "name": sponsor["name"],
        "url": sponsor.get("url"),
        "logo": sponsor.get("logo"),
        "logo_mono": sponsor.get("logo_mono"),
        "since": sponsor["since"],
        "until": sponsor["until"],
    }


def _absolute(sponsor: dict[str, str | None]) -> dict[str, str | None]:
    from app.core.config import BASE_URL

    site = BASE_URL.rstrip("/")
    return {**sponsor, **{key: f"{site}{sponsor[key]}" for key in ("logo", "logo_mono") if sponsor.get(key)}}


def payload(on: date | None = None) -> dict[str, Any]:
    """`tiers` and `sponsors` of `GET /api/buckme`, logos as full addresses on this site (never the image proxy)."""
    tiers = wall(on)
    return {
        "tiers": [
            {
                "key": t["key"],
                "name": t["name"],
                "monthly": t["monthly"],
                "yearly": t["yearly"],
                "places": t["places"],
                "open": t["open"],
                "logo": t["logo"],
                "perk": t["perk"],
            }
            for t in reversed(tiers)
        ],
        "sponsors": [{**_absolute(s), "tier": t["key"]} for t in tiers for s in t["sponsors"]],
    }
