"""Products built on the Rone Arena API, shown on the home and showcase pages.

Each feature lists the endpoints (method, OpenAPI path) it is built from, so
readers can open the same request in the playground and reproduce the page.
Anyone can add a project: the showcase issue form
(`.github/ISSUE_TEMPLATE/showcase.yml`) asks for one entry in exactly this
format, so an accepted submission is pasted into `SHOWCASE` as-is.
"""
from __future__ import annotations

import json
import re
from typing import Any

REPO_URL = "https://github.com/ridwaanhall/rone-arena-api"
SUBMIT_URL = f"{REPO_URL}/issues/new?template=showcase.yml"

SHOWCASE: list[dict[str, Any]] = [
    {
        "name": "Arena Academy",
        "url": "https://arena-academy.rone.dev/",
        "about": (
            "A hero encyclopedia and stats site for Mobile Legends: Bang Bang. Every hero page, "
            "ranking, and guide is rendered from public Rone Arena endpoints."
        ),
        "shows": "How to build a full website on the public hero and academy endpoints, without any sign-in.",
        "contributors": [("ridwaanhall", "https://ridwaanhall.com")],
        "features": [
            ("Home: top win rates this week", [("GET", "/api/heroes/rank")]),
            ("Hero list with role and lane filters", [("GET", "/api/heroes/positions")]),
            ("Hero page: lore, skills, relations", [("GET", "/api/heroes/{hero_identifier}"), ("GET", "/api/heroes/{hero_identifier}/relations")]),
            ("Hero page: stats and trends", [("GET", "/api/heroes/{hero_identifier}/stats"), ("GET", "/api/heroes/{hero_identifier}/trends")]),
            ("Hero page: skill combos", [("GET", "/api/heroes/{hero_identifier}/skill-combos")]),
            ("Hero page: counters and compatibility", [("GET", "/api/heroes/{hero_identifier}/counters"), ("GET", "/api/heroes/{hero_identifier}/compatibility")]),
            ("Hero page: builds and guides", [("GET", "/api/academy/heroes/{hero_identifier}/builds"), ("GET", "/api/academy/heroes/{hero_identifier}/recommended")]),
            ("Rankings by rank tier", [("GET", "/api/heroes/rank")]),
            ("Academy: roles, items, spells, emblems, ranks", [
                ("GET", "/api/academy/roles"),
                ("GET", "/api/academy/equipment"),
                ("GET", "/api/academy/spells"),
                ("GET", "/api/academy/emblems"),
                ("GET", "/api/academy/ranks"),
            ]),
            ("Tools: win-rate calculator", [("GET", "/api/addon/win-rate-calculator")]),
        ],
    },
    {
        "name": "Arena Card",
        "url": "https://arena-card.rone.dev/",
        "about": (
            "A player identity card. Players sign in with a code sent to their in-game mail and "
            "get their profile, ranked statistics, and match history on one page."
        ),
        "shows": "How to use the user endpoints: the verification-code sign-in, the JWT, and the signed-in player data.",
        "contributors": [("ridwaanhall", "https://ridwaanhall.com")],
        "features": [
            ("Sign in with an in-game code", [("POST", "/api/user/auth/send-vc"), ("POST", "/api/user/auth/login")]),
            ("Profile card: name, avatar, rank, region", [("GET", "/api/user/info")]),
            ("Ranked statistics", [("GET", "/api/user/stats"), ("GET", "/api/user/season")]),
            ("Match history and match details", [("GET", "/api/user/matches"), ("GET", "/api/user/matches/{match_id}")]),
            ("Most played heroes", [("GET", "/api/user/heroes/frequent"), ("GET", "/api/user/matches/hero/{hero_identifier}")]),
            ("Friends", [("GET", "/api/user/friends")]),
            ("Sign out", [("POST", "/api/user/auth/logout")]),
        ],
    },
    {
        "name": "MLA",
        "url": "https://mlakh.pages.dev",
        "about": "Khmer-first Mobile Legends: Bang Bang companion web app for Cambodian players with Patch 2.2.23 hero stats across ranks, lane-based counters, tier lists, 1v1 comparisons, and a lobby-screenshot draft counter, powered by scheduled static exports from Rone Arena API.",
        "shows": "How to sync Rone Arena endpoints into SQLite on a schedule and ship a fully static, bilingual (Khmer/English) Nuxt site with zero runtime API calls.",
        "contributors": [("Ucca Kool Thol", "https://github.com/TholUccaKool")],
        "features": [
            ("Home & Tier List: Patch 2.2.23 hero stats across ranks", [("GET", "/api/heroes"), ("GET", "/api/heroes/rank")]),
            ("Hero page: skills, relations, lane-based counters, and recommended builds", [
                ("GET", "/api/heroes/{hero_identifier}"),
                ("GET", "/api/heroes/{hero_identifier}/counters"),
                ("GET", "/api/heroes/{hero_identifier}/compatibility"),
                ("GET", "/api/academy/heroes/{hero_identifier}/counters"),
                ("GET", "/api/academy/heroes/{hero_identifier}/builds"),
            ]),
            ("1v1 Hero Comparison & Draft Helper (with lobby-screenshot counter scanner)", [
                ("GET", "/api/academy/heroes/{hero_identifier}/counters"),
                ("GET", "/api/heroes/rank"),
            ]),
            ("Items & Emblems catalog pages", [
                ("GET", "/api/academy/equipment"),
                ("GET", "/api/academy/equipment/expanded"),
                ("GET", "/api/academy/emblems"),
                ("GET", "/api/academy/spells"),
            ]),
        ],
    },
    {
        "name": "Dex",
        "url": "https://mlbbdex.com/en",
        "about": "A free hero stats and builds site for Mobile Legends: Bang Bang players, in nine languages: tier list by rank, counters, duos, builds, win-rate history, and a player profile after sign-in. A companion Discord bot posts the same data in servers.",
        "shows": "How to keep a large static site fresh on a rate-limited API: a scheduled sync caches answers, deduplicates calls and builds every hero page from the academy and hero endpoints, while sign-in uses the user endpoints at request time.",
        "contributors": [("Achedon12", "https://github.com/Achedon12")],
        "features": [
            ("Hero list and tier list by rank", [("GET", "/api/heroes"), ("GET", "/api/heroes/rank")]),
            ("Hero page: details and skill combos", [("GET", "/api/heroes/{hero_identifier}"), ("GET", "/api/heroes/{hero_identifier}/skill-combos")]),
            ("Hero page: counters, duos and teammates", [("GET", "/api/academy/heroes/{hero_identifier}/counters"), ("GET", "/api/heroes/{hero_identifier}/compatibility"), ("GET", "/api/academy/heroes/{hero_identifier}/teammates")]),
            ("Hero page: builds and recommended setups", [("GET", "/api/academy/heroes/{hero_identifier}/builds"), ("GET", "/api/academy/heroes/{hero_identifier}/recommended")]),
            ("Hero page: rate trends and win-rate history", [("GET", "/api/academy/heroes/{hero_identifier}/trends"), ("GET", "/api/academy/heroes/{hero_identifier}/win-rate/timeline")]),
            ("Items, emblems and battle spells", [("GET", "/api/academy/equipment"), ("GET", "/api/academy/emblems"), ("GET", "/api/academy/spells")]),
            ("Rank names and scale", [("GET", "/api/academy/ranks")]),
            ("Sign-in with the in-game mail code", [("POST", "/api/user/auth/send-vc"), ("POST", "/api/user/auth/login")]),
            ("Player profile: info, stats, seasons, most played heroes", [("GET", "/api/user/info"), ("GET", "/api/user/stats"), ("GET", "/api/user/season"), ("GET", "/api/user/heroes/frequent")]),
            ("Player match history and match details", [("GET", "/api/user/matches"), ("GET", "/api/user/matches/{match_id}")]),
        ],
    },
]


# Our own sites. The home page shows these only; community projects are on /showcase, under a heading of their own.
OWN_PROJECTS: tuple[str, ...] = ("Arena Academy", "Arena Card")

# What a listing takes, shown on /showcase and in its Markdown twin. The submission form asks for the same.
# A listing is free, so it stays a plain text credit: promotion is what the sponsor tiers are for.
RULES: list[tuple[str, str]] = [
    ("It runs on the API.", "The project calls Rone Arena endpoints, and anyone can open it now."),
    ("Text only.", "No logos, prices, offers or referral links."),
    ("Permission comes first.", "A project that earns money or belongs to a company needs written permission. Asking is free."),
    ("Some uses are not listed.", "Anything the Permissions page says is not allowed, such as account trading, gambling or cheats."),
    ("Links carry nofollow.", "A listing does not raise your site in search results."),
    ("It has to keep working.", "We remove a project that is offline or has stopped using the API."),
]


def slug(name: str) -> str:
    """Page anchor for a project; community names may carry any punctuation."""
    return "project-" + (re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "unnamed")


def with_playground_links(web_paths: dict[tuple[str, str], str]) -> list[dict[str, Any]]:
    """Attach the playground page for each endpoint a feature uses."""
    products = []
    for product in SHOWCASE:
        features = []
        for label, endpoints in product["features"]:
            features.append(
                {
                    "label": label,
                    "endpoints": [
                        {"method": method, "path": path, "web_path": web_paths.get((method, path))}
                        for method, path in endpoints
                    ],
                }
            )
        contributors = [{"name": name, "url": url} for name, url in product["contributors"]]
        products.append({**product, "slug": slug(product["name"]), "own": product["name"] in OWN_PROJECTS, "features": features, "contributors": contributors})
    return products


# The keys of one showcase entry, in order, with what to write in each.
ENTRY_KEYS: list[tuple[str, str]] = [
    ("name", "What the project is called. Keep \"MLBB\" and \"Mobile Legends\" out of the name; those marks belong to Moonton."),
    ("url", "Where anyone can open it right now: a website, an app store page, or a bot invite."),
    ("about", "One or two sentences: what it is and who it is for."),
    ("shows", "What another developer learns from it, for example which endpoint group or pattern it demonstrates."),
    ("contributors", "A list of (name, link) pairs, one per person to credit. The link can be a personal website, GitHub, X, or Instagram."),
    ("features", "A list of (feature, endpoints) pairs, one per page or feature. Endpoints are (method, path) pairs, with the path exactly as the API docs list it."),
]


def _text(value: str) -> str:
    # JSON string syntax is valid Python and always uses double quotes, like the file.
    return json.dumps(value, ensure_ascii=False)


def _pairs(pairs: list[tuple[str, str]]) -> str:
    return "[" + ", ".join(f"({_text(first)}, {_text(second)})" for first, second in pairs) + "]"


def format_entry(product: dict[str, Any]) -> str:
    """Write one entry as Python source, in the same layout as `SHOWCASE` above."""
    features = "\n".join(f"        ({_text(label)}, {_pairs(endpoints)})," for label, endpoints in product["features"])
    return (
        "{\n"
        f'    "name": {_text(product["name"])},\n'
        f'    "url": {_text(product["url"])},\n'
        f'    "about": {_text(product["about"])},\n'
        f'    "shows": {_text(product["shows"])},\n'
        f'    "contributors": {_pairs(product["contributors"])},\n'
        '    "features": [\n'
        f"{features}\n"
        "    ],\n"
        "},"
    )


def llm_prompt(base_url: str) -> str:
    """A prompt a contributor pastes into a coding assistant inside their own project."""
    example = format_entry(SHOWCASE[0])
    return f"""I want to submit this project to the Rone Arena API showcase: {base_url}showcase

Read this codebase and find every call to the Rone Arena API (paths that start with /api/, for example /api/heroes/rank or /api/user/info). Then write this project's showcase entry.

Rules:
- Use only what the code shows. Do not invent features, URLs, or endpoints.
- Write each endpoint as a (method, path) pair, with the path exactly as the API docs list it and path parameters in braces: ("GET", "/api/heroes/{{hero_identifier}}/stats"), not ("GET", "/api/heroes/1/stats"). The full list is at {base_url}api/openapi.json
- features: one (feature, endpoints) pair per page or feature. Group calls under the page that shows their data.
- about: one or two plain sentences. shows: one sentence on what another developer can learn from this project.
- contributors: one (name, link) pair per person. The link can be a personal website, GitHub, X, or Instagram.
- The project name must not contain "MLBB" or "Mobile Legends".
- Plain text only: no prices, offers, slogans or referral links in any field.
- If you cannot find something (the live URL, my name or link), write "TODO" so I can fill it in.

Output format: one Python dict literal, in a ```python code block, with exactly the keys, order, and layout of this example. Use double-quoted strings and tuples, keep the trailing comma after the closing brace, and write nothing else in the block:

```python
{example}
```

If the project shows ads, sells anything (subscriptions, paid tiers, top-ups) or belongs to a company, tell me after the code block that it needs written permission first, and that some uses are not allowed: {base_url}permissions

After the code block, give me one link that opens the submission form with the entry already filled in: {SUBMIT_URL}&title=%5BShowcase%5D%3A%20<project name, URL-encoded>&entry=<the entry, URL-encoded>
"""
