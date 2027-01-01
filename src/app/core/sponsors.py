"""Sponsor tiers and the one list of sponsors, shared by both Arena sites.

`GET /api/buckme` serves it (`sponsors` and `tiers` in `support.payload()`), the `/buckme` page and the
showcase read it here, and Arena Academy reads the API answer, so a sponsor is added once, in `SPONSORS`.

Rules (kept by the tests):
- Sponsors show on the websites only: never in a game-data answer or header, in `llms.txt` or
  `llms-full.txt`, or on a page twin other than `/buckme.md`.
- A sponsor whose period is over (`until` is past) or has not started is hidden everywhere.
- Logo tiers hold a fixed number of places (`places`); the others are unlimited.
- Logos are stored on our own site, under `public/images/sponsors/`: `logo` in full colour for `/buckme`,
  `logo_mono` in one colour (drawn in the text colour) for every other place. Both should contain the sponsor's name.
- Every place is always drawn (`places()`): Title under the heading of the home page and the docs, Title and Gold in the
  band on the home page, Title, Gold and Silver in the docs and in every footer, all tiers on `/buckme`. An open place
  carries its tier's name ("Gold sponsor 2") and leads to the tiers, so visitors see where each tier shows.
- One price covers Rone Arena API and Arena Academy. App partner is for apps built on the API.

To add a sponsor, after the email and the payment are checked:

    {"name": "Example", "url": "https://example.com", "tier": "silver", "since": "2027-01-01",
     "until": "2027-01-31", "logo": "/images/sponsors/example.svg", "logo_mono": "/images/sponsors/example-mono.svg"}

`until` is the last paid day. A supporter is a name only, so its entry has no `url`. App partners may add `"showcase": "<name in web/showcase.py>"` for the badge.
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

# Open places of an unlimited tier shown on /buckme before anyone joins it, and the tiers whose name already says what it is.
SAMPLE_NAMES = {"app-partner": 4, "backer": 4, "supporter": 6}
NAME_IS_ENOUGH = {"app-partner", "backer", "supporter"}

BOTH_SITES = "One price covers both sites: Rone Arena API and Arena Academy."
EMAIL = "hello@rone.dev"
# Saweria's terms rule out commercial use and anything in return, and a Sociabuzz payer declares that the payment is not
# commercial, so neither may sell a tier. A rupiah tier is agreed by email.
RUPIAH_SIMPLE = "Saweria and Sociabuzz are for simple support: any amount, whenever you like, without a tier."
RUPIAH_TIER = f"To pay for a tier in rupiah, email {EMAIL} before you pay."
RUPIAH_PRICE = "The price follows Bank Indonesia's JISDOR rate on the day you pay, rounded up to Rp 1.000."
RUPIAH_NOTE = f"{RUPIAH_SIMPLE} {RUPIAH_TIER} {RUPIAH_PRICE}"
JISDOR_URL = "https://www.bi.go.id/id/statistik/informasi-kurs/jisdor/default.aspx"
RULES: list[tuple[str, str]] = [
    ("Logo tiers: email first.", f"Write to {EMAIL} before you pay. We answer within 3 business days."),
    ("No extra access.", "Sponsors get the same limits, support and say as everyone else."),
    ("Not accepted:", "cheats, boosting, account trading, gambling and crypto tokens."),
    ("Refunds.", "If we cannot accept a sponsorship, we return your payment minus the platform's fees."),
]

# The sponsors. The website's pages are drawn at a deploy, so a past entry leaves them with the first deploy after `until`.
SPONSORS: list[dict[str, str]] = [
    {"name": "@jxffb", "tier": "supporter", "since": "2027-01-01", "until": "2027-03-02"},
]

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


def _slots(tier: dict[str, Any], members: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Every place of a tier in order: its sponsors, then the open ones named after the tier.

    An unlimited tier has no open places, so it shows sample names only until its first sponsor joins.
    """
    total = tier["places"] or (0 if members else SAMPLE_NAMES[tier["key"]])
    name = tier["name"] if tier["key"] in NAME_IS_ENOUGH else f"{tier['name']} sponsor"
    taken = [{"sponsor": member, "label": member["name"]} for member in members]
    return taken + [{"sponsor": None, "label": name if total == 1 else f"{name} {n}"} for n in range(len(members) + 1, total + 1)]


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
                "slots": _slots(tier, members),
            }
        )
    return rows


def places(on: date | None = None) -> dict[str, list[dict[str, Any]]]:
    """The places outside /buckme by tier (`title`, `gold`, `silver`), open ones included."""
    return {tier["key"]: tier["slots"] for tier in wall(on) if tier["key"] in {"title", "gold", "silver"}}


def open_tiers(on: date | None = None) -> list[dict[str, Any]]:
    """The tiers of `places()` with an open place, largest first: what pointing at one of them explains."""
    return [tier for tier in wall(on) if tier["key"] in {"title", "gold", "silver"} and tier["open"]]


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
