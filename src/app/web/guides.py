"""Guides shown on `/guides`, their Markdown twins and the sitemap.

A step may show a picture from `public/images/guides/<image>.png`. Its `marks` explain the
numbered circles drawn on that picture, in order. The pictures are taken by
`scripts/guide_screenshots.py`, which holds the element each number points at: change a page
or a step's marks, then run that script again (a test keeps the two in step).
"""
from __future__ import annotations

from typing import Any

from app.core.config import EDGE_RATE_LIMIT_REQUESTS, EDGE_RATE_LIMIT_SECONDS, PUBLIC_API_HOSTS

_PRIMARY = PUBLIC_API_HOSTS[0][2]
_MIRROR = PUBLIC_API_HOSTS[1][2]
_UPDATED = "2026-11-28"

# Pixel size of each picture, so the page keeps its space while it loads (a test compares them with the files).
IMAGE_SIZES: dict[str, tuple[int, int]] = {
    "docs-answer": (1440, 900),
    "docs-code": (1440, 900),
    "docs-form": (1030, 1008),
    "docs-search": (720, 301),
    "docs-tour": (1440, 900),
    "esports-page": (1440, 900),
    "home-base-url": (1440, 900),
    "sign-in": (560, 630),
    "simulator": (1042, 1074),
    "swagger-authorize": (730, 347),
    "swagger-overview": (1440, 900),
    "swagger-response": (1431, 793),
    "swagger-try": (1431, 651),
}

GUIDE_TOPICS: dict[str, str] = {
    "Start here": "Find your way around, then get your first answer.",
    "Heroes and builds": "Draft help and hero pages.",
    "Esports": "League tables, matches and what-ifs.",
    "Player data and AI agents": "Your own records, and using the API from AI tools.",
}


def _step(heading: str, *body: str, image: str = "", alt: str = "", marks: list[tuple[str, str]] | None = None, code: str = "", note: str = "") -> dict[str, Any]:
    return {"heading": heading, "body": list(body), "image": image, "alt": alt, "marks": marks or [], "code": code, "note": note}


def _guide(slug: str, topic: str, title: str, summary: str, minutes: int, about: str, steps: list[dict[str, Any]]) -> dict[str, Any]:
    return {"slug": slug, "topic": topic, "title": title, "summary": summary, "minutes": minutes, "about": about, "updated": _UPDATED, "steps": steps}


GUIDES: list[dict[str, Any]] = [
    _guide(
        "use-the-docs-pages",
        "Start here",
        "Use the docs pages",
        "Find an endpoint, fill in its form, send it and read the answer, all in the browser.",
        5,
        "/docs",
        [
            _step(
                "Know the screen",
                "Open Docs in the top bar and pick a group, for example Heroes. Every endpoint of that group is on the page, each with its own form.",
                "On a phone or tablet the list on the left becomes a dropdown named Endpoint.",
                image="docs-tour",
                alt="The Heroes docs page with six numbered marks",
                marks=[
                    ("Group tabs.", "Switch between Heroes, Academy, Esports, Player and Tools. The number is how many endpoints each group has."),
                    ("Filter.", "Type part of a name or path to shorten the list below. Press Esc to clear it."),
                    ("Endpoint list.", "Select a name to open that endpoint on its own page. GET reads data, POST sends data."),
                    ("Base URL switch.", "Choose the host your requests go to. Primary is selected unless you change it."),
                    ("Method and path.", "The address you would call from your own code."),
                    ("Search.", "Looks through every endpoint from any page. The / key and Ctrl K open it too."),
                ],
            ),
            _step(
                "Fill in the form",
                "Open Hero counters. Each field is one parameter. The small text beside a label gives the parameter's real name and where it goes: in the path or in the query.",
                "A red star marks a required field. The other fields already hold their default values.",
                image="docs-form",
                alt="The Hero counters form with five numbered marks",
                marks=[
                    ("Hero identifier.", "A hero's number or name. miya, Miya and 1 are the same hero."),
                    ("Past days.", "How far back the statistics go."),
                    ("Rank.", "Which rank tier the statistics come from."),
                    ("Send request.", "Sends the real call to the API."),
                    ("Answer area.", "On a wide screen the answer appears here, beside the form. On a smaller screen it appears below."),
                ],
            ),
            _step(
                "Read the answer",
                "The status line tells you whether it worked: 200 means success. Then pick how you want to look at the data.",
                image="docs-answer",
                alt="A sent request showing its status and a table of the answer, with four numbered marks",
                marks=[
                    ("Status.", "The answer's code and how long it took."),
                    ("Table, JSON, Code.", "Three views of the same request."),
                    ("View switch.", "Changes the table between key and value rows and keys as column headings."),
                    ("The data.", "Nested objects become nested tables, and image addresses show a preview."),
                ],
            ),
            _step(
                "Copy the code",
                "The Code tab writes the request you just sent in eight languages, with your values already filled in.",
                image="docs-code",
                alt="The Code tab with four numbered marks",
                marks=[
                    ("Code tab.", "Opens the snippets."),
                    ("Language.", "curl, python, javascript, go, node, php, java or csharp."),
                    ("Copy Snippet.", "Puts the code on your clipboard."),
                    ("Snippet.", "Paste it into your project and run it."),
                ],
            ),
            _step(
                "Jump anywhere with search",
                "Press / on any page and type what you are looking for. Use the up and down arrows, then Enter.",
                image="docs-search",
                alt="The search box listing endpoints for the word counters, with three numbered marks",
                marks=[
                    ("Search field.", "Type words from a name or a path, such as counters or ph standings."),
                    ("Highlighted result.", "Enter opens this one."),
                    ("Group.", "Which part of the API the result belongs to."),
                ],
            ),
        ],
    ),
    _guide(
        "use-swagger-ui",
        "Start here",
        "Use Swagger UI",
        "Try any endpoint in Swagger UI, read its answer and authorize with your sign-in token.",
        5,
        "/api/docs",
        [
            _step(
                "Open Swagger UI",
                "Select Swagger UI in the docs tabs, or open /api/docs. It lists the same endpoints as the docs pages, in the standard OpenAPI layout that many developers already know.",
                image="swagger-overview",
                alt="The top of Swagger UI with four numbered marks",
                marks=[
                    ("Name and version.", "The API's name and the release you are reading."),
                    ("Authorize.", "Where you paste your sign-in token. Only the player endpoints need it."),
                    ("Group.", "Endpoints are grouped. Select a group name to fold or unfold it."),
                    ("Endpoint row.", "Method, path and name. Select the row to open it."),
                ],
            ),
            _step(
                "Try it out",
                "Open GET /api/heroes/{hero_identifier}/counters and select Try it out. The fields become editable.",
                image="swagger-try",
                alt="An opened Swagger UI endpoint with editable fields and three numbered marks",
                marks=[
                    ("Hero identifier.", "Type a hero name or number, for example miya."),
                    ("Rank.", "Pick the rank tier, for example mythic."),
                    ("Execute.", "Sends the request."),
                ],
            ),
            _step(
                "Read the response",
                "Scroll down to Server response. Swagger UI shows the exact request it sent as well as the answer.",
                image="swagger-response",
                alt="A Swagger UI server response with four numbered marks",
                marks=[
                    ("Curl.", "The same request as a command you can paste into a terminal."),
                    ("Request URL.", "The full address, with your values in it."),
                    ("Code.", "200 means success."),
                    ("Response body.", "The JSON answer. The icons in its corner copy or download it."),
                ],
                note="The Responses list further down shows example answers, not your live answer. Your answer is under Server response.",
            ),
            _step(
                "Authorize for player endpoints",
                "Player endpoints answer only for the signed-in player. Sign in on the website (see the sign-in guide), open your name in the top bar and select Copy JWT. Then select Authorize in Swagger UI and paste it.",
                image="swagger-authorize",
                alt="The Authorize window of Swagger UI with two numbered marks",
                marks=[
                    ("Value.", "Paste the token here, without the word Bearer."),
                    ("Authorize.", "Keeps the token for every request you send from this page."),
                ],
                note="A token gives access to your player data. Do not share it or post a screenshot of it. It expires after about a day.",
            ),
        ],
    ),
    _guide(
        "first-request",
        "Start here",
        "Make your first request",
        "Call the hero list from the browser, from a terminal and from code. No key and no sign-up.",
        3,
        "/api/heroes",
        [
            _step(
                "Pick your base URL",
                "Every address starts with the base URL. The home page shows it with a switch and a Copy button.",
                image="home-base-url",
                alt="The top of the home page with four numbered marks",
                marks=[
                    ("Host switch.", "Primary or Mirror. Both serve the same API."),
                    ("Base URL.", "What every request starts with."),
                    ("Copy.", "Copies the base URL."),
                    ("Live table.", "Real numbers from the API, with the request that produced them written underneath."),
                ],
            ),
            _step("Open it in the browser", "Paste this into the address bar. You get the newest heroes as JSON.", code=f"{_PRIMARY}/heroes?size=5"),
            _step("Call it from a terminal", "The same request with curl.", code=f'curl "{_PRIMARY}/heroes?size=5"'),
            _step(
                "Call it from code",
                "Rows sit in data.records, and each row's own fields are under data. A code of 0 means success.",
                code=f'const res = await fetch("{_PRIMARY}/heroes?size=5");\nconst {{ data }} = await res.json();\nfor (const row of data.records) {{\n  console.log(row.data.hero_id, row.data.hero.data.name);\n}}',
            ),
        ],
    ),
    _guide(
        "choose-a-host",
        "Start here",
        "Primary or Mirror: which host to use",
        "Both hosts serve the same API. When to switch, and how to fall back in your code.",
        2,
        "base URL",
        [
            _step("The two hosts", f"Primary is {_PRIMARY} and is the one to use by default. Mirror is {_MIRROR}. They run the same code and give the same answers."),
            _step(
                "When to switch",
                f"Switch when a request fails with a server error (500 or higher), times out, or returns a web page where you expected JSON. A 429 is a request to slow down: on the mirror, more than {EDGE_RATE_LIMIT_REQUESTS} requests in {EDGE_RATE_LIMIT_SECONDS} seconds from one address gets one, so wait a few seconds. A 429 with the code UPSTREAM_RATE_LIMITED means the game service is busy: wait a few minutes instead of retrying quickly. Errors such as 404 or 422 mean the request itself is wrong, and the other host will say the same.",
            ),
            _step(
                "Fall back in code",
                "Try the primary host first and the mirror second.",
                code=f'const HOSTS = ["{_PRIMARY}", "{_MIRROR}"];\n\nasync function arena(path) {{\n  for (const base of HOSTS) {{\n    try {{\n      const res = await fetch(base + path);\n      if (res.status < 500) return res.json();\n    }} catch {{\n      // network error: try the next host\n    }}\n  }}\n  throw new Error("Both hosts failed");\n}}\n\nconst standings = await arena("/esports/id/standings");',
            ),
        ],
    ),
    _guide(
        "hero-counters",
        "Heroes and builds",
        "Find the counters for a hero",
        "Who beats Miya in Mythic this week, with names and win rate gains.",
        4,
        "/api/heroes/{hero}/counters",
        [
            _step("Ask for the counters", "days is the window (1, 3, 7, 15 or 30) and rank is the tier.", code=f'curl "{_PRIMARY}/heroes/miya/counters?days=7&rank=mythic"'),
            _step(
                "Understand the answer",
                "data.records[0].data describes the hero you asked about. Its sub_hero list holds the heroes that do best against it, and increase_win_rate says by how much, as a fraction: 0.026 is 2.6 percentage points. sub_hero_last holds the heroes that do worst against it.",
            ),
            _step(
                "Add the names",
                "The counters list uses hero numbers, so fetch the hero list once and look the names up.",
                code=f'import httpx\n\nbase = "{_PRIMARY}"\nheroes = httpx.get(f"{{base}}/heroes?size=200").json()["data"]["records"]\nnames = {{row["data"]["hero_id"]: row["data"]["hero"]["data"]["name"] for row in heroes}}\n\nanswer = httpx.get(f"{{base}}/heroes/miya/counters?days=7&rank=mythic").json()\nfor counter in answer["data"]["records"][0]["data"]["sub_hero"]:\n    print(names[counter["heroid"]], f"{{counter[\'increase_win_rate\']:+.1%}}")',
                note="The hero list changes only when a new hero is released, so keep it instead of fetching it every time.",
            ),
        ],
    ),
    _guide(
        "builds-by-lane",
        "Heroes and builds",
        "Show recommended builds by lane",
        "Turn the item numbers of a build into names and pictures for a build card.",
        6,
        "/api/academy/heroes/{hero}/builds",
        [
            _step("Ask for the builds", "lane is required: exp, mid, roam, jungle or gold.", code=f'curl "{_PRIMARY}/academy/heroes/miya/builds?lane=gold&rank=mythic"'),
            _step(
                "Understand the answer",
                "data.records[0].data.build is a list of builds. Each has equipid (the core item numbers), build_pick_rate and build_win_rate, both as fractions.",
            ),
            _step(
                "Add item names and pictures",
                "The item list gives equipname and equipicon for every equipid.",
                code=f'import httpx\n\nbase = "{_PRIMARY}"\nrows = httpx.get(f"{{base}}/academy/equipment?size=500").json()["data"]["records"]\nitems = {{row["data"]["equipid"]: row["data"] for row in rows}}\n\nanswer = httpx.get(f"{{base}}/academy/heroes/miya/builds?lane=gold&rank=mythic").json()\nfor build in answer["data"]["records"][0]["data"]["build"]:\n    names = [items[number]["equipname"] for number in build["equipid"] if number in items]\n    print(f"{{build[\'build_win_rate\']:.1%}} win:", ", ".join(names))',
                note="equipicon is already a web address you can use as an image source.",
            ),
        ],
    ),
    _guide(
        "league-table",
        "Esports",
        "Put a league table on your site",
        "Standings for MPL Indonesia, Philippines, Malaysia or Cambodia, refreshed every five minutes.",
        5,
        "/api/esports/{league}/standings",
        [
            _step(
                "See it first",
                "The Esports page shows what the data looks like.",
                image="esports-page",
                alt="The MPL Indonesia page with five numbered marks",
                marks=[
                    ("League tabs.", "id, ph, my and kh in the addresses."),
                    ("Standings table.", "Rank, team, matches won and lost, net game wins and match points."),
                    ("Playoff line.", "Teams under the heavy line miss the playoffs."),
                    ("Matches.", "The current week, in your own time zone."),
                    ("As JSON.", "Opens the endpoint that gives you the same table."),
                ],
            ),
            _step("Ask for the standings", "Change id to ph, my or kh for the other leagues.", code=f'curl "{_PRIMARY}/esports/id/standings"'),
            _step(
                "Draw the table",
                "This fills an HTML table that has an id of standings. Browsers may call the API directly.",
                code=f'const res = await fetch("{_PRIMARY}/esports/id/standings");\nconst {{ standings }} = await res.json();\nconst table = document.querySelector("#standings");\nfor (const row of standings) {{\n  const line = table.insertRow();\n  for (const value of [row.rank, row.team.name, row.match_point, row.net_game_win]) {{\n    line.insertCell().textContent = value;\n  }}\n}}',
                note="Answers are cached for five minutes, so asking more often brings nothing new. Please credit the league as the source.",
            ),
        ],
    ),
    _guide(
        "simulate-a-season",
        "Esports",
        "Simulate the rest of a season",
        "Choose results on the simulator, or send them to the API and get the projected table back.",
        5,
        "/api/esports/{league}/standings/simulate",
        [
            _step(
                "Use the simulator page",
                "Open Esports, then Simulator. Pick a result for any match and the table updates.",
                image="simulator",
                alt="The standings simulator with four numbered marks",
                marks=[
                    ("League.", "Start from a real season or build a custom league."),
                    ("Settings.", "How many teams miss the playoffs, and how future matches are guessed."),
                    ("Projected table.", "Points, net games, playoff chance and status for every team."),
                    ("Match result.", "Choose 2-0, 2-1, 1-2 or 0-2. Changed matches are marked."),
                ],
            ),
            _step(
                "Do it from code",
                "Send only the matches you want to change. An empty list returns the current table.",
                code=f'curl -X POST "{_PRIMARY}/esports/ph/standings/simulate" \\\n  -H "Content-Type: application/json" \\\n  -d \'{{"results": [{{"week": 8, "team1": "RORA", "team2": "TWIS", "score1": 0, "score2": 2}}]}}\'',
                note="Team names and weeks must match the league's schedule. Read them from the schedule endpoint first.",
            ),
            _step("Read the result", "standings lists every team with match_point, net_game_win, status (clinched, alive or eliminated) and playoff_probability."),
        ],
    ),
    _guide(
        "sign-in",
        "Player data and AI agents",
        "Sign in with an in-game code",
        "Send yourself a code in the game, sign in and keep the token safe.",
        5,
        "/api/user/auth",
        [
            _step(
                "Find your numbers",
                "In the game, open your profile. Your Role ID is the long number under your name, and the Zone ID is the number in brackets beside it.",
            ),
            _step(
                "Sign in on the website",
                "Open any docs page and select Sign In.",
                image="sign-in",
                alt="The sign-in window with four numbered marks",
                marks=[
                    ("Role ID.", "Your player number."),
                    ("Zone ID.", "Your server number."),
                    ("Send VC.", "Sends a verification code to your in-game mail. It lasts 5 minutes."),
                    ("Code.", "Type the code from the mail, then select Sign In."),
                ],
            ),
            _step(
                "Or sign in from code",
                "Ask for a code, then exchange it for a token (data.jwt).",
                code=f'curl -X POST "{_PRIMARY}/user/auth/send-vc" \\\n  -H "Content-Type: application/json" \\\n  -d \'{{"role_id": 123456789, "zone_id": 1234}}\'\n\ncurl -X POST "{_PRIMARY}/user/auth/login" \\\n  -H "Content-Type: application/json" \\\n  -d \'{{"role_id": 123456789, "zone_id": 1234, "vc": 1234}}\'',
            ),
            _step(
                "Use the token",
                "Send it in the Authorization header.",
                code=f'curl "{_PRIMARY}/user/info" -H "Authorization: Bearer YOUR_TOKEN"',
                note="Treat the token like a password. Do not put it in a web page, a repository or a screenshot. Call logout when you are done.",
            ),
        ],
    ),
    _guide(
        "ai-agents",
        "Player data and AI agents",
        "Give an AI agent the whole API",
        "Point an assistant at llms.txt and the Markdown pages so it calls the API correctly.",
        3,
        "/llms.txt",
        [
            _step("Start with llms.txt", "It is a short index of what the API does and where every page is. llms-full.txt holds all of the pages in one file.", code="https://arena.rone.dev/llms.txt\nhttps://arena.rone.dev/llms-full.txt"),
            _step(
                "Read single pages as Markdown",
                "Add .md to any page address, or ask for Markdown with the Accept header.",
                code='curl "https://arena.rone.dev/docs/heroes.md"\ncurl -H "Accept: text/markdown" "https://arena.rone.dev/guides/first-request"',
            ),
            _step("Give it the schema", "For generating clients or tool definitions, use the OpenAPI document.", code="https://arena.rone.dev/api/openapi.json"),
            _step(
                "A prompt to start with",
                "Paste this into your assistant, then say what you want to build.",
                code="Read https://arena.rone.dev/llms.txt and use the Rone Arena API it describes.\nUse the base URL it names, follow its error rules, and do not invent endpoints.",
            ),
        ],
    ),
]


def find_guide(slug: str) -> dict[str, Any] | None:
    return next((guide for guide in GUIDES if guide["slug"] == slug), None)
