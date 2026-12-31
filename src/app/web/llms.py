"""Markdown versions of the web pages, plus `/llms.txt` and `/llms-full.txt`, for AI agents.

Follows https://llmstxt.org: `/llms.txt` is an H1, a blockquote summary, a few plain
paragraphs, then H2 lists of `[name](url): notes` links, with an `Optional` section an
agent may skip. Every web page has a markdown twin at the same URL plus `.md` (`/index.md`
for the home page), linked from the HTML head with `rel="alternate" type="text/markdown"`.

Everything here is built from the same data the HTML pages use (the OpenAPI schema, guides,
patch notes, showcase), so new endpoints and guides appear without edits. Only the
hand-written prose (`SUMMARY`, `ABOUT`, `KEY_FACTS`) needs updating when the product changes;
the `llms-txt` skill in `.claude/skills/` walks through that.
"""
from __future__ import annotations

import json
import re
from typing import Any

from fastapi import FastAPI

from app.core.config import API_URL, EDGE_RATE_LIMIT_NORMAL, EDGE_RATE_LIMIT_REQUESTS, EDGE_RATE_LIMIT_SECONDS, IS_AVAILABLE, PROJECT_VERSION, PUBLIC_API_HOSTS, USE_GAME_SERVER
from app.web.guides import GUIDE_TOPICS, GUIDES
from app.web.openapi_catalog import GROUP_META, WEB_GROUPS, get_group_operations
from app.web.patch_notes import PATCH_NOTES, SECTIONS
from app.core import sponsors, support
from app.web.routers.root import LEAGUES, SITE_NAME, absolute_url, donation, long_date, markdown_path, month_name
from app.web.credits import DATA_CREDITS
from app.web import permissions
from app.web.showcase import OWN_PROJECTS, RULES, SHOWCASE, SUBMIT_URL

SUMMARY = (
    "Free, unofficial REST API for Mobile Legends: Bang Bang game data: heroes, win rates, "
    "builds, counters, academy guides, official news and patch notes (also read change by change, per patch and per hero), videos and fan art, hero lore and comics, player records, pro league results and team "
    "rosters, returned as JSON, "
    "with interactive web docs."
)

ABOUT = (
    "Rone Arena is a community-maintained project. It is not affiliated with or endorsed by "
    "Moonton; the game is named only to describe the data. Data comes from publicly accessible "
    "game services and is provided for informational and educational use. " + DATA_CREDITS
)

KEY_FACTS: list[str] = [
    (
        "Base URL: `{api}` (primary, the default). The same app is also served at `{mirror}` (mirror). "
        "Every endpoint is a GET or POST under `/api/` and answers JSON."
    ),
    "Each app sends its own free API key in the `X-API-Key` header on `arena.rone.dev`; from 1 February 2027 requests without one are refused (HOSTED_API_TERMS.md says how to get one). Public endpoints need no sign-in; `user` endpoints need `Authorization: Bearer <jwt>`, "
    "obtained by `POST /api/user/auth/send-vc` (a code sent to the player's in-game mail) then `POST /api/user/auth/login`."
    + ("" if USE_GAME_SERVER else " They are turned off right now and answer 503 `USER_ENDPOINT_NOT_AVAILABLE`."),
    "Heroes are addressed by numeric ID or by name (`hero_identifier`, for example `1` or `miya`).",
    "Lore endpoints (`/api/lore/...`) take `lang` = `en`, `id`, `ms`, `pt` or `es` only; their items carry a `detail` path to the next endpoint, and their lists have `has_more` instead of a total.",
    "Search everything at once with `GET /api/search?q=...` (heroes, items, spells, emblems, news, videos); each result has a `detail` path to its full data.",
    "News, videos, fan art, lore and patch notes come as RSS or Atom feeds: `/api/feeds/{{news|videos|fan-art|lore|patches}}.rss` (or `.atom`), with the list endpoints' `channel` filter.",
    "`/api/patches/{{version}}` (or `latest`) reads the official patch notes into sections, heroes and items, each change marked `buff`, `nerf`, `adjust`, `new` or `revamp`, with `before`/`after` values; `?hero=` keeps one hero, and `/api/heroes/{{hero}}/patches` gathers one hero's changes from every patch in one request. Each section has a `scope`: `all`, `mythical-honor` or `mode`. Patch notes are always the English posts. There is no skin list: the game's data has no skin names.",
    "Answers carry only game data: the source's internal ids and staff fields are removed, and channels are given as `{{key, title}}`, where `key` is the value the `channel` filter takes.",
    "Fan art (`/api/media/fan-art`) belongs to the players who made it: show the artist credit in its title next to the picture.",
    "Image URLs in responses go through the wsrv.nl image proxy.",
    "A 503 response means maintenance or high traffic; read `alternative_endpoint` in the body for a fallback host.",
    "A 503 `UPSTREAM_UNAVAILABLE` means the game service itself refuses that data (the deprecated hero ratings, offline since Dec 2026); the other host will say the same.",
    f"`arena.rone.dev` allows {EDGE_RATE_LIMIT_REQUESTS} requests every {EDGE_RATE_LIMIT_SECONDS} seconds per IP on `/api/` paths; over that it answers a plain 429 and blocks the address for 10 seconds, so wait and send requests one at a time."
    + (f" This is lowered for now because the game's server blocked us; it returns to {EDGE_RATE_LIMIT_NORMAL} after 3 months without a block." if EDGE_RATE_LIMIT_REQUESTS != EDGE_RATE_LIMIT_NORMAL else ""),
    "Send a User-Agent that names your app and a contact, for example `MyApp/1.0 (+https://example.com; me@example.com)`. Patch-only reference data (items, emblems, spells, roles, ranks, the hero list, positions) is cached for 6 hours: cache it on your side too.",
    "A 429 `UPSTREAM_RATE_LIMITED` means the game service is throttling; back off for a few minutes instead of retrying in parallel.",
    "Use is free, funded by the community, and for use that makes no profit from the API: personal projects, community tools and an individual's own stream are fine. "
    f"Written permission from RoneAI (hello@rone.dev) is needed for: {'; '.join(permissions.NEEDS_PERMISSION)}. "
    f"Not allowed: {'; '.join(permissions.NOT_ALLOWED)}. {permissions.RULES_START} A permission covers this service only, not the game's data, names or images, which remain Moonton's. "
    "Show a visible credit: \"Data from Rone Arena API (https://arena.rone.dev). Game data © Moonton.\" Full rules: HOSTED_API_TERMS.md in the repository.",
    "Public hero, academy and esports answers carry an `ETag`. Send it back as `If-None-Match` to get `304 Not Modified` with no body when nothing changed.",
    "Hero, academy, news, media and lore answers are cached on the server for about 10 minutes. While the game service refuses requests, the last good answer (up to a day old) is returned with the header `X-Rone-Upstream-Cache: STALE`.",
    "If one host answers 5xx or times out, call the other: both run the same code and data.",
    "The full machine-readable schema is the OpenAPI document at `{openapi}`.",
    "Any page of the website also answers markdown at its own URL when asked with `Accept: text/markdown`.",
]

# Response examples longer than this are cut in the per-endpoint pages so a page stays readable.
_MAX_EXAMPLE_CHARS = 6000


def _url(path: str) -> str:
    return absolute_url(path)


def _md_url(path: str) -> str:
    return absolute_url(markdown_path(path))


def _cell(value: object) -> str:
    """Text safe to put in one markdown table cell."""
    text = re.sub(r"\s*\n\s*", " ", str(value if value is not None else "")).strip()
    return text.replace("|", "\\|")


def _first_sentence(text: str) -> str:
    """The opening sentence of a description, skipping list items and "Path parameters:" lead-ins."""
    for line in text.splitlines():
        line = line.strip()
        if line and not line.startswith("-") and not line.endswith(":"):
            return re.split(r"(?<=\.)\s", line, maxsplit=1)[0]
    return ""


def _fence(body: str, lang: str = "") -> str:
    # A longer fence than any backtick run inside keeps the block intact.
    longest = max((len(run) for run in re.findall(r"`+", body)), default=0)
    ticks = "`" * max(3, longest + 1)
    return f"{ticks}{lang}\n{body}\n{ticks}"


def _all_operations(app: FastAPI) -> list[tuple[str, dict[str, Any]]]:
    return [(group, operation) for group in WEB_GROUPS for operation in get_group_operations(app, group)]


def _operation_line(operation: dict[str, Any]) -> str:
    notes = _first_sentence(str(operation["description"])) or str(operation["summary"])
    flags = []
    if operation["requires_auth"]:
        flags.append("sign-in required")
    if operation["deprecated"]:
        flags.append("deprecated")
    suffix = f" ({', '.join(flags)})" if flags else ""
    return (
        f"- [{operation['method']} {operation['api_path']}]({_md_url(str(operation['web_path']))}): "
        f"{operation['summary']}{suffix}. {notes}"
    ).rstrip()


def _key_facts() -> list[str]:
    return [
        "- " + fact.format(
            api=PUBLIC_API_HOSTS[0][2],
            mirror=PUBLIC_API_HOSTS[1][2],
            openapi=_url("/api/openapi.json"),
        )
        for fact in KEY_FACTS
    ]


def _status_note() -> list[str]:
    if IS_AVAILABLE:
        return []
    return ["", "**Service notice:** the API is currently restricted (maintenance or high traffic). See " + _url("/") + "."]


def _guide_line(guide: dict[str, Any]) -> str:
    return f"- [{guide['title']}]({_md_url('/guides/' + guide['slug'])}): {guide['summary']}"


# --- llms.txt -------------------------------------------------------------------------


def llms_txt(app: FastAPI) -> str:
    lines = [
        f"# {SITE_NAME}",
        "",
        f"> {SUMMARY}",
        "",
        f"{ABOUT} Current version: {PROJECT_VERSION}.",
        *_status_note(),
        "",
        *_key_facts(),
        "",
        "Every page listed below is markdown. Each page of the website has the same markdown twin: "
        "add `.md` to its URL (the home page is `/index.md`).",
        "",
        "## Docs",
        "",
        f"- [Overview]({_md_url('/')}): what the API covers, how to call it, and every endpoint by group",
        f"- [OpenAPI schema]({_url('/api/openapi.json')}): the machine-readable definition of every endpoint, parameter and response",
        f"- [Swagger UI]({_url('/api/docs')}): interactive API docs",
        f"- [Docs pages]({_md_url('/docs')}): every endpoint with a request form",
        f"- [What's new]({_md_url('/whats-new')}): what changed in each release, in plain words",
        f"- [Showcase]({_md_url('/showcase')}): projects built on the API and the endpoints each page calls",
        f"- [Permissions]({_md_url('/permissions')}): every written permission to use the API commercially (also {absolute_url('/permissions.json')})",
        f"- [Support]({_md_url('/buckme')}): sponsor tiers in US dollars, and simple support in US dollars or rupiah",
        f"- [Esports]({_md_url('/esports')}): league standings and matches",
        f"- [Standings simulator]({_md_url('/esports/simulator')}): change match results and re-rank a pro league table, or a custom league",
    ]

    lines += ["", "## Guides", "", *[_guide_line(guide) for guide in GUIDES]]

    for group in WEB_GROUPS:
        meta = GROUP_META[group]
        lines += ["", f"## {meta['title']} endpoints", "", f"{meta['description']} Group page: {_md_url(f'/docs/{group}')}", ""]
        lines += [_operation_line(operation) for operation in get_group_operations(app, group)]

    lines += ["", "## Optional", ""]
    lines += [f"- [Full text]({_url('/llms-full.txt')}): every page above in one file"]
    lines += [f"- [Guides index]({_md_url('/guides')}): all guides by topic"]
    return "\n".join(lines) + "\n"


def llms_full_txt(app: FastAPI) -> str:
    """Every markdown page in one file, for agents that want the whole site in context."""
    parts = [home_markdown(app), standings_markdown(), whats_new_markdown(), showcase_markdown(), permissions_markdown(), support_markdown(include_sponsors=False)]
    parts += [guide_markdown(guide) for guide in GUIDES]
    parts += [endpoint_markdown(group, operation, include_response=False) for group, operation in _all_operations(app)]
    return "\n\n---\n\n".join(part.strip() for part in parts) + "\n"


# --- pages ----------------------------------------------------------------------------


def home_markdown(app: FastAPI) -> str:
    operations = _all_operations(app)
    lines = [
        f"# {SITE_NAME}",
        "",
        f"> {SUMMARY}",
        "",
        ABOUT,
        *_status_note(),
        "",
        "## How to call it",
        "",
        *_key_facts(),
        "",
        "Example:",
        "",
        _fence(f"curl {_url('/api/heroes/rank')}", "bash"),
        "",
        "## Pages",
        "",
        f"- Docs: {_md_url('/docs')} (forms for every endpoint, with readable answers and code in eight languages)",
        f"- Swagger UI: {_url('/api/docs')}",
        f"- Guides: {_md_url('/guides')}",
        f"- Esports: {_md_url('/esports')}",
        f"- Standings simulator: {_md_url('/esports/simulator')}",
        f"- Showcase: {_md_url('/showcase')}",
        f"- Permissions: {_md_url('/permissions')}",
        f"- What's new: {_md_url('/whats-new')}",
        f"- Support: {_md_url('/buckme')}",
        f"- Python SDK: `pip install rone-arena`",
        "",
        f"## Endpoints ({len(operations)} in {len(WEB_GROUPS)} groups)",
    ]
    for group in WEB_GROUPS:
        lines += ["", f"### {GROUP_META[group]['title']}", "", str(GROUP_META[group]["description"]), ""]
        lines += [_operation_line(operation) for operation in get_group_operations(app, group)]
    return "\n".join(lines) + "\n"


def group_markdown(app: FastAPI, group: str) -> str:
    meta = GROUP_META[group]
    operations = get_group_operations(app, group)
    lines = [
        f"# {meta['title']} endpoints",
        "",
        f"> {meta['description']} Part of the {SITE_NAME}: {_md_url('/')}",
        "",
        f"{len(operations)} endpoints. Each link opens that endpoint's full reference.",
        "",
        *[_operation_line(operation) for operation in operations],
    ]
    return "\n".join(lines) + "\n"


def _parameter_row(parameter: dict[str, Any]) -> str:
    type_name = f"array of {parameter['item_type']}" if parameter["is_array"] else str(parameter["type"])
    notes = [str(parameter["description"] or "")]
    if parameter["enum_values"]:
        notes.append("One of: " + ", ".join(f"`{value}`" for value in parameter["enum_values"]) + ".")
    if parameter["minimum"] is not None or parameter["maximum"] is not None:
        notes.append(f"Range: {parameter['minimum'] if parameter['minimum'] is not None else ''}..{parameter['maximum'] if parameter['maximum'] is not None else ''}.")
    default = f"`{parameter['default_display']}`" if parameter["default_display"] else ""
    return "| " + " | ".join(
        _cell(value)
        for value in (
            f"`{parameter['name']}`",
            parameter["location"],
            type_name,
            "yes" if parameter["required"] else "no",
            default,
            " ".join(note for note in notes if note),
        )
    ) + " |"


def _curl(operation: dict[str, Any]) -> str:
    query = [
        f"{parameter['name']}={parameter['default_display'] or '<' + parameter['name'] + '>'}"
        for parameter in operation["parameters"]
        if parameter["location"] == "query" and parameter["required"]
    ]
    url = _url(str(operation["api_path"])) + (("?" + "&".join(query)) if query else "")
    parts = [f"curl -X {operation['method']} '{url}'"]
    if operation["requires_auth"]:
        parts.append("-H 'Authorization: Bearer <jwt>'")
    if operation["request_body"]:
        body = json.dumps(json.loads(operation["request_body"]["example_json"]))
        parts += ["-H 'Content-Type: application/json'", f"-d '{body}'"]
    return " \\\n  ".join(parts)


def endpoint_markdown(group: str, operation: dict[str, Any], include_response: bool = True) -> str:
    group_title = GROUP_META[group]["title"]
    lines = [
        f"# {operation['summary']}",
        "",
        f"> `{operation['method']} {operation['api_path']}`: {group_title} endpoint of the {SITE_NAME}.",
        "",
    ]
    if operation["deprecated"]:
        lines += ["**Deprecated:** still answers, but will not receive further work. Prefer another endpoint.", ""]
    if operation["requires_auth"]:
        lines += [
            "**Sign-in required:** send `Authorization: Bearer <jwt>`. Get the JWT from "
            "`POST /api/user/auth/send-vc` then `POST /api/user/auth/login`.",
            "",
        ]
    description = str(operation["description"]).strip()
    if description:
        lines += [description, ""]

    lines += ["## Request", "", f"`{operation['method']} {_url(str(operation['api_path']))}`", ""]
    if operation["parameters"]:
        lines += [
            "### Parameters",
            "",
            "| Name | In | Type | Required | Default | Description |",
            "| --- | --- | --- | --- | --- | --- |",
            *[_parameter_row(parameter) for parameter in operation["parameters"]],
            "",
        ]
    if operation["request_body"]:
        lines += [
            "### Request body",
            "",
            f"`{operation['request_body']['content_type']}`" + (", required" if operation["request_body"]["required"] else ""),
            "",
            _fence(str(operation["request_body"]["example_json"]), "json"),
            "",
        ]
    lines += ["### Example", "", _fence(_curl(operation), "bash"), ""]

    example = operation.get("response_example_json")
    if include_response and example:
        if len(example) > _MAX_EXAMPLE_CHARS:
            example = example[:_MAX_EXAMPLE_CHARS].rstrip() + "\n... (cut; see the OpenAPI schema for the full example)"
        lines += ["## Example response", "", _fence(str(example), "json"), ""]

    lines += [
        "## Links",
        "",
        f"- Try it in the docs: {_url(str(operation['web_path']))}",
        f"- {group_title} endpoints: {_md_url(f'/docs/{group}')}",
        f"- OpenAPI schema: {_url('/api/openapi.json')}",
    ]
    return "\n".join(lines) + "\n"


def standings_markdown() -> str:
    lines = [
        "# Standings simulator: try different results in a pro league table",
        "",
        "> Change match results and see the table, the playoff line and the eliminations move. Start from the real "
        "Indonesian, Philippine, Malaysian or Cambodian season, or build a custom league with 2 to 20 teams.",
        "",
        f"Interactive page: {_url('/esports/simulator')}. The same calculator is an API, below.",
        "",
        "## Rules",
        "",
        "- Every match is first to 2 games, so a finished match is 2-0, 2-1, 1-2 or 0-2. A 1-1 needs a deciding game.",
        "- A team earns 1 match point per match won.",
        "- Ranking: match points, then net game wins (games won minus games lost), then head-to-head among the "
        "tied teams (match wins, then net game wins between them). A tie that survives all three is `unresolved`.",
        "- These rules rebuild the official Indonesian, Philippine, Malaysian and Cambodian tables exactly. Net game wins come before head-to-head.",
        "- Indonesia, the Philippines and Malaysia play a double round robin (every pair meets twice), Cambodia a single one. "
        "A custom league is a double round robin with as many weeks as teams and one fewer match per week than teams.",
        "- Teams that miss the playoffs are the bottom of the table: the last 3 in Indonesia, the last 2 in the "
        "Philippines and Malaysia, the last 4 in Cambodia, and a number you choose in a custom league (default 3).",
        "- Each team gets a status: `clinched` (certain to be in the playoffs), `eliminated` (certain to miss them) or "
        "`alive`. It is exact at the end of the season and conservative before it.",
        "- Each team has `playoff_probability`: its chance in percent (full precision) of finishing in the playoff spots, "
        "from simulating the matches still to play. With `model` `form` (default) a team's chance in a match follows its "
        "record so far, with `even` it is a coin flip; the winner takes a match 2-0 in 62% of cases, the real share. "
        "`simulations` (100 to 20000) sets the sample; omit it to let the server choose. Clinched teams read 100 and "
        "eliminated teams 0. The same request always gives the same numbers, accurate to about one percentage point.",
        "",
        "## API",
        "",
        f"- [POST /api/esports/{{league}}/standings/simulate]({_md_url('/docs/esports/{league}/standings/simulate')}): "
        "the live Indonesia (`id`), Philippines (`ph`), Malaysia (`my`) or Cambodia (`kh`) season with any results you override",
        f"- [POST /api/esports/standings/calculate]({_md_url('/docs/esports/standings/calculate')}): "
        "a custom league from team names (default Team A, Team B, ...) and results",
        "",
        "Override a match by sending `week`, `team1`, `team2`, `score1`, `score2` in `results` (either team order; "
        "omit both scores to clear a match). Send `{\"results\": []}` for the current table.",
        "",
        _fence(
            "\n".join(
                [
                    f"curl -X POST '{_url('/api/esports/ph/standings/simulate')}' \\",
                    "  -H 'Content-Type: application/json' \\",
                    """  -d '{"results": [{"week": 8, "team1": "RORA", "team2": "TWIS", "score1": 0, "score2": 2}]}'""",
                ]
            ),
            "bash",
        ),
    ]
    return "\n".join(lines) + "\n"


def permissions_markdown() -> str:
    """The `.md` twin of /permissions: how to ask, the register, statuses and conditions."""
    counts = permissions.counts()
    lines = [
        "# Permissions: commercial use of the Rone Arena API",
        "",
        "> Every written permission to use the Rone Arena API for something that earns money, or for a company. Free use that makes no profit needs no permission, and is listed only if its maker asks.",
        "",
        f"Active: {counts['Active']}, pending: {counts['Pending']}. Machine-readable: {absolute_url('/permissions.json')}",
        "",
        "## Do you need it?",
        "",
        "Personal projects, community tools and your own stream do not. Ask before a free project starts to earn money.",
        "",
        "Needs permission:",
        "",
        *(f"- **{letter}, {kind}:** {use}" for (letter, kind), use in zip(permissions.KINDS, permissions.NEEDS_PERMISSION, strict=True)),
        "",
        "Not allowed:",
        "",
        *(f"- {use}" for use in permissions.NOT_ALLOWED),
        "",
        permissions.RULES_START,
        "",
        "## How to get permission",
        "",
        "1. Email hello@rone.dev, answering every line of the request below. It asks all we need to decide.",
        "2. We reply within three business days with your permission number, the User-Agent to send, the conditions and a request to support the "
        "project. Only that reply is a permission: no answer yet is not a yes.",
        "3. Send that exact User-Agent on every request, and show the credit on every page with the data.",
        "4. Your entry is listed as Pending, and turns Active once we see your User-Agent in our traffic. Not seen within 30 days, it ends. An event is listed for its dates and ends by itself.",
        "5. We check every month that each User-Agent is still seen and within the rate limit, which a permission does not raise. Once a year we ask if the details are still right. A permission can be withdrawn with 30 days' notice, and stays listed with its status.",
        "",
        "```text",
        permissions.REQUEST_EMAIL,
        "```",
        "",
        "Example (made-up details):",
        "",
        "```text",
        permissions.EXAMPLE_EMAIL,
        "```",
        "",
        f"We would reply with a User-Agent such as `{permissions.EXAMPLE_USER_AGENT}`: the project, its address and the permission number.",
        "",
        "Send exactly the User-Agent we assign: it names your project and contains your permission number. Never put an email address in it, because User-Agents are published here.",
    ]
    for entry in (permissions.public_record(item) for item in permissions.PERMISSIONS):
        holder = entry["holder"] + (f" ({entry['contact']})" if entry["contact"] else "")
        seen = month_name(entry["seen"] + "-01") if entry["seen"] else "not yet"
        lines += [
            "",
            f"## {entry['ref']}: {entry['project']} ({entry['status']})",
            "",
            entry["scope"],
            "",
            f"- Site: {entry['url'] or 'no public address yet'}",
            f"- Holder: {holder}",
            f"- Country: {entry['country']}",
            *(
                [f"- User-Agent: `{entry['assigned_user_agent']}`", f"- Seen in traffic: {seen}"]
                if entry["assigned_user_agent"]
                else ["- User-Agent: none, it only uses the overlays"]
            ),
        ]
        if entry["switching"]:
            lines.append(f"- Seen as `{entry['user_agent']}`; switching to the assigned User-Agent now")
        lines += [
            f"- Granted: {long_date(entry['granted'])}",
            f"- Ends: {long_date(entry['ends'])}",
            "- Conditions: " + ", ".join(f"{c['key']} {c['name']}" for c in entry["conditions"]),
        ]
        lines += [f"- Extra: {extra}" for extra in entry["extra"]]
    lines += ["", "## What the statuses mean", ""]
    lines += [f"- **{status}:** {text}" for status, text in permissions.STATUSES.items()]
    lines += ["", "## The conditions", "", "Each permission lists the ones it carries, and keeps those it was given with.", ""]
    lines += [f"- **{key} {name}.** {text}" for key, (name, text) in permissions.CONDITIONS.items()]
    lines += [
        "",
        "## What we publish",
        "",
        "The project, holder, country, use, User-Agent, dates, status and conditions. Never an email address, a phone number or traffic "
        "figures, and a person's name only if they agree. We use the contact's name and email only to manage the permission, and "
        "delete them when you ask or a year after it ends.",
        "",
        "If your site earns money with the API, through ads, subscriptions, sponsorship or anything else, we recommend you support the "
        f"project ({absolute_url('/buckme')}). It keeps the API free for everyone. It is a recommendation, not a condition: your "
        "permission never depends on it. The two are separate: a sponsorship does not give permission for commercial use, and a "
        "permission is not a sponsorship.",
    ]
    return "\n".join(lines) + "\n"


def showcase_markdown() -> str:
    lines = [
        "# Showcase: projects built on the Rone Arena API",
        "",
        "> Projects built on the Rone Arena API, with the endpoints behind each page.",
        "",
        f"Add your own project with one issue: {SUBMIT_URL}",
        "",
        "What we list:",
        "",
        *(f"- {title} {text}" for title, text in RULES),
        "",
        "A listing is free. It is not a sponsorship, an endorsement or a permission.",
    ]
    for product in SHOWCASE:
        credits = ", ".join(f"[{name}]({link})" for name, link in product["contributors"])
        lines += [
            "",
            f"## {product['name']}",
            "",
            f"{product['url']}",
            "",
            "Made by RoneAI." if product["name"] in OWN_PROJECTS else "Made by the community.",
            "",
            str(product["about"]),
            "",
            f"What it shows: {product['shows']}",
            "",
            f"Contributors: {credits}",
            "",
            "| Feature | Endpoints |",
            "| --- | --- |",
        ]
        for label, endpoints in product["features"]:
            calls = ", ".join(f"`{method} {path}`" for method, path in endpoints)
            lines.append(f"| {_cell(label)} | {_cell(calls)} |")
    return "\n".join(lines) + "\n"


def whats_new_markdown() -> str:
    lines = [
        "# What's new in Rone Arena",
        "",
        "> What is new, improved, fixed and removed in each release, in plain words. Newest first.",
    ]
    for release in PATCH_NOTES:
        lines += ["", f"## {release['version']} ({release['date']})", "", str(release["summary"])]
        for key, heading in SECTIONS:
            points = release.get(key) or []
            if points:
                lines += ["", f"### {heading}", "", *[f"- {point}" for point in points]]
    return "\n".join(lines) + "\n"


def support_markdown(include_sponsors: bool = True) -> str:
    """The `/buckme` twin. Sponsors are named only here, never in `llms-full.txt` (`include_sponsors=False`)."""
    goal = donation()
    lines = ["# Support Rone Arena API", "", f"> {support.INTRO}", ""]
    progress = f"{goal['now_text']} of {goal['next_text']}" if goal["next"] else f"{goal['now_text']}, all three goals covered"
    stages = ", ".join(f"{stage['text']} {stage['label']}" for stage in goal["stages"])
    lines += [f"Raised this {goal['period']}: {progress}. Goals: {stages}. {support.FUNDING}", ""]
    lines += ["## Sponsor", ""]
    lines += [f"- [{name}]({href})" for name, href in support.usd_links()]
    lines += ["", f"{support.WHERE} {sponsors.BOTH_SITES}", ""]
    lines += ["| Tier | Monthly | Yearly | What you get | Places |", "| --- | ---: | ---: | --- | ---: |"]
    for tier in reversed(sponsors.wall()):
        places = "Unlimited" if tier["places"] is None else ("Full" if tier["open"] == 0 else f"{tier['open']} left")
        lines.append(f"| {tier['name']} | ${tier['monthly']:,} | ${tier['yearly']:,} | {tier['perk']} | {places} |")
    if include_sponsors:
        lines += ["", "## Sponsors", ""]
        current = [(tier, sponsor) for tier in sponsors.wall() for sponsor in tier["sponsors"]]
        lines += [f"- {sponsor['name']} ({tier['name']})" for tier, sponsor in current] or ["No sponsors yet: every place is open."]
    lines += ["", "## Support in rupiah", "", f"{sponsors.RUPIAH_NOTE} JISDOR rate: {sponsors.JISDOR_URL}", ""]
    lines += [f"- [{name}]({href})" for name, href in support.rupiah_links()]
    lines += ["", "## Good to know", "", *[f"- **{head}** {text}" for head, text in sponsors.RULES]]
    lines += ["", f"The same goal, links and tiers as JSON: {API_URL}buckme"]
    return "\n".join(lines) + "\n"


def docs_markdown(app: FastAPI) -> str:
    lines = [
        "# Docs",
        "",
        f"> Every endpoint of the {SITE_NAME} with a request form. Machine-readable schema: {_url('/api/openapi.json')}",
        "",
        f"- [Swagger UI]({_url('/api/docs')})",
        f"- [ReDoc]({_url('/api/redoc')})",
        "",
        "## Groups",
        "",
    ]
    lines += [
        f"- [{GROUP_META[group]['title']}]({_md_url(f'/docs/{group}')}) ({len(get_group_operations(app, group))} endpoints): {GROUP_META[group]['description']}"
        for group in WEB_GROUPS
    ]
    return "\n".join(lines) + "\n"


def esports_markdown() -> str:
    lines = [
        "# Esports",
        "",
        "> Standings and matches of the professional leagues, read from their official sites and refreshed every five minutes.",
        "",
        *[f"- [{name}]({_md_url(f'/esports/{code}')})" for code, name in LEAGUES.items()],
        f"- [Standings simulator]({_md_url('/esports/simulator')})",
    ]
    return "\n".join(lines) + "\n"


def league_markdown(league: str) -> str:
    name = LEAGUES[league]
    lines = [
        f"# {name}",
        "",
        f"> Regular season standings and matches of {name}, from the league's official site.",
        "",
        f"- Standings as JSON: `GET {_url(f'/api/esports/{league}/standings')}`",
        f"- Schedule as JSON: `GET {_url(f'/api/esports/{league}/schedule')}`",
        f"- Playoffs as JSON: `GET {_url(f'/api/esports/{league}/playoffs')}`",
        f"- Interactive page: {_url(f'/esports/{league}')}",
    ]
    return "\n".join(lines) + "\n"


def guides_markdown() -> str:
    lines = ["# Guides", "", "> Task by task walkthroughs for the Rone Arena API."]
    for topic, summary in GUIDE_TOPICS.items():
        lines += ["", f"## {topic}", "", summary, "", *[_guide_line(guide) for guide in GUIDES if guide["topic"] == topic]]
    return "\n".join(lines) + "\n"


def guide_markdown(guide: dict[str, Any]) -> str:
    lines = [f"# {guide['title']}", "", f"> {guide['summary']}", "", f"{guide['minutes']} min read · {_url('/guides/' + guide['slug'])}"]
    for number, step in enumerate(guide["steps"], start=1):
        lines += ["", f"## {number}. {step['heading']}"]
        for paragraph in step["body"]:
            lines += ["", paragraph]
        if step["image"]:
            lines += ["", f"![{step['alt']}]({_url('/images/guides/' + step['image'] + '.png')})"]
        if step["marks"]:
            lines += ["", *[f"{index}. **{name}** {text}" for index, (name, text) in enumerate(step["marks"], start=1)]]
        if step["code"]:
            lines += ["", _fence(step["code"])]
        if step["note"]:
            lines += ["", f"> **Note:** {step['note']}"]
    return "\n".join(lines) + "\n"
