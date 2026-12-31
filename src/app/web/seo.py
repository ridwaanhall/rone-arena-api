"""What search engines and link previews are told about each page.

- `CARDS`: one 1200x630 link-preview card per kind of page. The pictures in
  `public/images/og/` are drawn from this data by the `brand-assets` skill
  (`build.py --only card`); a test keeps every card on disk.
- `structured_data`-style helpers: schema.org JSON-LD for the page types.

Cards carry no version numbers or counts, so they do not go stale.
"""
from __future__ import annotations

from typing import Any

from app.web.guides import GUIDES
from app.web.openapi_catalog import GROUP_META, WEB_GROUPS

# Share platforms cache pictures by address: raise this when the look of the cards changes.
CARD_REVISION = 3
CARD_SIZE = (1200, 630)


def _card(title: str, mark: str, text: str, *columns: tuple[str, str], label: str = "Free REST API", alt: str = "") -> dict[str, Any]:
    return {"title": title, "mark": mark, "text": text, "columns": list(columns), "label": label, "alt": alt or f"{title} {mark}".strip() + ": " + text}


_GROUP_COLUMNS: dict[str, list[tuple[str, str]]] = {
    "heroes": [("Rank", "Win, pick and ban"), ("Counters", "And teammates"), ("Detail", "Skills and lore"), ("Wallpapers", "Desktop and phone")],
    "academy": [("Items", "And emblems"), ("Builds", "By lane and rank"), ("Trends", "Over 30 days"), ("Guides", "From players")],
    "esports": [("Standings", "Four MPL leagues"), ("Schedule", "And playoffs"), ("Teams", "And rosters"), ("Statistics", "Whole season")],
    "user": [("Sign in", "In-game code"), ("Profile", "Name and rank"), ("Matches", "Your record"), ("Heroes", "Most played")],
    "news": [("Patch", "Patch notes"), ("Events", "And esports"), ("Bulletin", "Announcements"), ("Search", "By title")],
    "media": [("Videos", "Trailers and patches"), ("Heroes", "Videos by hero"), ("Fan art", "With credits"), ("Banners", "Home page")],
    "lore": [("Heroes", "Full stories"), ("Regions", "And history"), ("Comics", "Teasers, side stories"), ("Metaverse", "And events")],
    "addon": [("Win rate", "Wins you need"), ("IP lookup", "Country and region")],
}

CARDS: dict[str, dict[str, Any]] = {
    "home": _card(
        "Rone Arena", "API", "Game data for Mobile Legends: Bang Bang, as JSON. Free, with a key for each app.",
        ("Heroes", "Rates and counters"), ("Academy", "Builds and items"), ("Esports", "Four leagues"), ("Guides", "Step by step"),
    ),
    "docs": _card("API", "Docs", "Every endpoint with a request form that sends the real call and shows the answer.", ("Search", "Press / anywhere"), ("Try", "In the browser"), ("Copy", "Eight languages"), ("Swagger", "And ReDoc"), label="Documentation"),
    **{
        f"docs-{group}": _card(str(GROUP_META[group]["title"]), "endpoints", str(GROUP_META[group]["description"]), *_GROUP_COLUMNS[group], label="Documentation")
        for group in WEB_GROUPS
    },
    "esports": _card("MPL", "standings", "League tables and matches from the official sites, refreshed every five minutes.", ("Indonesia", "id"), ("Philippines", "ph"), ("Malaysia", "my"), ("Cambodia", "kh"), label="Esports"),
    **{
        f"esports-{code}": _card("MPL", country, f"Regular season standings and this week's matches of MPL {country}.", ("Table", "Points and net games"), ("Matches", "Current week"), ("JSON", f"/api/esports/{code}"), ("Simulator", "What if"), label="Esports")
        for code, country in (("id", "Indonesia"), ("ph", "Philippines"), ("my", "Malaysia"), ("kh", "Cambodia"))
    },
    "simulator": _card("Standings", "simulator", "Change match results and watch the table, the playoff line and eliminations move.", ("Real", "Seasons"), ("Custom", "Leagues"), ("Odds", "Playoff chance"), ("API", "Same engine"), label="Esports"),
    "guides": _card("Step by step", "guides", "Walkthroughs with marked pictures: the docs pages, Swagger, hosts, heroes, esports and sign-in.", ("Start", "First request"), ("Heroes", "Counters, builds"), ("Esports", "Tables"), ("Agents", "llms.txt"), label="Guides"),
    **{
        f"guide-{guide['slug']}": _card(guide["title"], "", guide["summary"], (f"{len(guide['steps'])} steps", f"{guide['minutes']} min read"), ("About", guide["about"]), label=f"Guide · {guide['topic']}")
        for guide in GUIDES
    },
    "showcase": _card("Built on the", "API", "Community projects, with the endpoints behind each of their pages.", ("Projects", "Working examples"), ("Endpoints", "Page by page"), ("Yours", "Add it"), label="Showcase"),
    "whats-new": _card("What's", "new", "Every release in plain words: new, improved, fixed and removed.", ("Releases", "From GitHub"), ("Filter", "By type of change"), ("Feed", "Follow along"), label="Release notes"),
    "support": _card("Support", "the project", "Rone Arena API and Arena Academy are free, funded by the community. Sponsor them or give once.", ("Sponsor", "Monthly or yearly"), ("Logo", "On both sites"), ("Rupiah", "QRIS and e-wallets"), label="Community"),
}


def card_path(key: str) -> str:
    return f"/images/og/{key if key in CARDS else 'home'}-{CARD_REVISION}.png"


def card_alt(key: str) -> str:
    return CARDS.get(key, CARDS["home"])["alt"]


# --- schema.org ------------------------------------------------------------------------


def _publisher(base_url: str) -> dict[str, Any]:
    return {"@type": "Organization", "@id": f"{base_url}#publisher", "name": "RoneAI", "url": "https://rone.dev/"}


def web_page(kind: str, *, base_url: str, url: str, name: str, description: str, **extra: Any) -> dict[str, Any]:
    return {
        "@context": "https://schema.org",
        "@type": kind,
        "name": name,
        "description": description,
        "url": url,
        "inLanguage": "en",
        "isPartOf": {"@type": "WebSite", "@id": f"{base_url}#website", "name": "Rone Arena API", "url": base_url},
        "publisher": _publisher(base_url),
        **extra,
    }


def item_list(entries: list[tuple[str, str]]) -> dict[str, Any]:
    """`(name, absolute url)` pairs as the main list of a collection page."""
    return {
        "@type": "ItemList",
        "numberOfItems": len(entries),
        "itemListElement": [{"@type": "ListItem", "position": position, "name": name, "url": url} for position, (name, url) in enumerate(entries, start=1)],
    }


def article(*, base_url: str, url: str, headline: str, description: str, modified: str, images: list[str]) -> dict[str, Any]:
    return {
        "@context": "https://schema.org",
        "@type": "TechArticle",
        "headline": headline,
        "description": description,
        "url": url,
        "mainEntityOfPage": url,
        "image": images,
        "datePublished": modified,
        "dateModified": modified,
        "inLanguage": "en",
        "author": _publisher(base_url),
        "publisher": _publisher(base_url),
    }
