"""Written permissions to use the hosted Rone Arena API commercially: shown on `/permissions`.

The hosted terms (`HOSTED_API_TERMS.md`, "Use: free, funded by the community") make every commercial use need
written permission from RoneAI, and say every permission is listed here. Free use that makes no profit needs no
permission and is not listed. This register covers the Rone Arena API only.

This file holds the PUBLIC fields only; it lives in a public repository. The full records (contact names and
emails, consent, notes, the emails sent) are kept privately by RoneAI, outside this repository.

Rules for an entry (tests enforce them):

- `ref` is `P-YYYY-NNN`, unique, never reused; a withdrawn or ended permission keeps its entry and its status.
- `assigned_user_agent` is the User-Agent RoneAI gives the holder (condition C3). It always contains the `ref`, so
  every permission can be found in the traffic by its number, and never contains an email address.
- `user_agent` is the User-Agent last seen in our traffic, or None while none is seen. `seen` is the month it was
  first seen ("2026-12"), or None.
- Status: Pending (granted, not seen yet), Active (seen), Withdrawn (taken back by RoneAI after notice), Ended
  (stopped by the holder, not seen within 30 days, or no answer to the yearly check). Active needs `user_agent` and `seen`.
- `switch_by`: when the holder must be sending `assigned_user_agent`, if `user_agent` differs from it.
- `url` is the project's public address (https), or None while it has none, such as a private pilot.
- Nothing private: no email address, phone number or traffic figure in any field.
- `contact` is a person's name and is personal data (Indonesia's Law 27/2022): set it only once that person has
  agreed, together with `contact_consent: True`. Until then the holder is shown by business or project name.
"""

from __future__ import annotations

from typing import Any

# The bullets of HOSTED_API_TERMS.md, word for word (a test compares them), so /permissions, its twin and llms.txt
# state the same rule. Change the terms first, both languages, then these.
NEEDS_PERMISSION: tuple[str, ...] = (
    "selling a product built on the data (paid apps or bots, subscriptions, paid tiers)",
    "ads, sponsorship, affiliate or top-up links in an app, website or bot that shows the data",
    "a public page or app run by a company or shop, even if it sells nothing there",
    "paid-entry tournaments, sponsored shows, and broadcasts run by a company or organisation",
)
NOT_ALLOWED: tuple[str, ...] = (
    "reselling the raw data or access to this API",
    "buying, selling or renting game accounts, and boosting services",
    "gambling or betting of any kind",
    "cheats, or any other tool that breaks the game's terms",
    "promoting crypto tokens",
)
# Shown with the two lists: part of them is new. Drop it after that day.
RULES_START = "New from 1 February 2027: the company or shop rule, and the not-allowed uses. Until then the earlier terms apply."

# The standard conditions, in the order the emails list them. A permission keeps the ones it was given with: C6 and C7
# came on 22 December 2026, so earlier entries carry C1 to C5 unless their holder agreed to the new ones.
CONDITIONS: dict[str, tuple[str, str]] = {
    "C1": ("Credit", "Shows \"Data from Rone Arena API. Game data © Moonton.\" with a link to arena.rone.dev on every page that shows the data."),
    "C2": ("Rate limit", "Stays under 50 requests every 10 seconds per IP on arena.rone.dev; going over blocks the address for 10 seconds."),
    "C3": ("Identifies itself", "Sends the User-Agent we assign, which contains the permission number."),
    "C4": ("Public data only", "Uses no player or account endpoints."),
    "C5": ("No reselling", "Does not resell the data or access to the API."),
    "C6": ("Tells us of changes", "Tells us before the project changes its owner, its address or how it earns money, and answers our yearly check within 30 days."),
    "C7": ("Game rights stay Moonton's", "Covers the use of our service only. The holder makes sure the project follows Moonton's terms."),
}

STATUSES: dict[str, str] = {
    "Pending": "Granted; its User-Agent is not seen in our traffic yet.",
    "Active": "Granted, and its User-Agent is seen in our traffic.",
    "Withdrawn": "Taken back by RoneAI, after notice.",
    "Ended": "Stopped by the holder, not seen within 30 days, or no answer to the yearly check.",
}

# No end date: it runs until RoneAI withdraws it.
ENDS_UNTIL_PLANS = "Until withdrawn, with at least 30 days' notice"

# The email a project sends to ask (shown on the page, with a copy button). Every line maps to a field: the public
# ones go straight into PERMISSIONS, the private ones only into RoneAI's own records.
REQUEST_EMAIL = """To: hello@rone.dev
Subject: Permission to use the Rone Arena API

Project name:
Address (URL):
Holder (business or project name to show):
Country:
What it does:
How it earns money (ads, sales, top-up links, paid entry...):
Requests per day (about):

Private, never published:
Contact name:
Contact email:
May we show the contact name on /permissions? (yes/no):"""

# A filled-in request with made-up details, shown under the blank one.
EXAMPLE_EMAIL = """To: hello@rone.dev
Subject: Permission to use the Rone Arena API

Project name: Hero Guide ID
Address (URL): https://heroguide.example.com
Holder (business or project name to show): Hero Guide ID
Country: Indonesia
What it does: Hero builds and counters in Indonesian
How it earns money (ads, sales, top-up links, paid entry...): Display ads
Requests per day (about): 2,000, cached 1 hour

Private, never published:
Contact name: Budi Santoso
Contact email: budi@example.com
May we show the contact name on /permissions? (yes/no): no"""

# What we would assign that example: the project, its address and the permission number, never an email.
EXAMPLE_USER_AGENT = "HeroGuide/1.0 (+https://heroguide.example.com; P-2026-000)"

PERMISSIONS: list[dict[str, Any]] = [
    {
        "ref": "P-2026-001",
        "status": "Active",
        "project": "KedaiPabz Arena page",
        "url": "https://kedaipabz.xyz/mlbb-arena",
        "holder": "KedaiPabz",
        "contact": None,
        "contact_consent": False,
        "country": "Malaysia",
        "scope": "A free page of hero, academy and esports data on a game top-up store, which links to the store.",
        "assigned_user_agent": "KedaiPabz-Arena/1.0 (+https://kedaipabz.xyz; P-2026-001)",
        "user_agent": "KedaiPabz-MLBB-Arena/2.0 (+https://kedaipabz.xyz)",
        "seen": "2026-12",
        "switch_by": "2026-12-02",
        "granted": "2026-12-02",
        "ends": ENDS_UNTIL_PLANS,
        "conditions": ["C1", "C2", "C3", "C4", "C5"],
        "extra": [],
    },
    {
        "ref": "P-2026-002",
        "status": "Active",
        "project": "MLA",
        "url": "https://mlakh.pages.dev",
        "holder": "MLA",
        "contact": None,
        "contact_consent": False,
        "country": "Cambodia",
        "scope": "Display ads and a diamond top-up partner link on a Khmer companion site that syncs data on a schedule.",
        "assigned_user_agent": "MLA/1.0 (+https://mlakh.pages.dev; P-2026-002)",
        "user_agent": "MLA/1.0 (+https://mlakh.pages.dev; P-2026-002)",
        "seen": "2026-12",
        "switch_by": "2026-12-02",
        "granted": "2026-12-02",
        "ends": ENDS_UNTIL_PLANS,
        "conditions": ["C1", "C2", "C3", "C4", "C5"],
        "extra": [],
    },
    {
        "ref": "P-2026-003",
        "status": "Active",
        "project": "MLBB Stats",
        "url": "https://mlbb-stats.com",
        "holder": "MLBB Stats",
        "contact": None,
        "contact_consent": False,
        "country": "Switzerland",
        "scope": "A free tier list, hero builds, counters, synergies and draft assistant in English and Russian, with no ads, sales or top-up links, that syncs public hero data once a day.",
        "assigned_user_agent": "MLBB-Stats/1.0 (+https://mlbb-stats.com; P-2026-003)",
        "user_agent": "MLBB-Stats/1.0 (+https://mlbb-stats.com; P-2026-003)",
        "seen": "2026-12",
        "switch_by": "2026-12-11",
        "granted": "2026-12-11",
        "ends": ENDS_UNTIL_PLANS,
        "conditions": ["C1", "C2", "C3", "C4", "C5"],
        "extra": [],
    },
    {
        "ref": "P-2026-005",
        "status": "Pending",
        "project": "Draft Master",
        "url": None,
        "holder": "Draft Master",
        "contact": None,
        "contact_consent": False,
        "country": "Russia",
        "scope": "A private pilot of an Android app that suggests hero picks, bans and builds during the draft, with optional subscriptions planned.",
        "assigned_user_agent": "DraftMaster/1.0 (Android; P-2026-005)",
        "user_agent": None,
        "seen": None,
        "switch_by": None,
        "granted": "2026-12-22",
        "ends": ENDS_UNTIL_PLANS,
        "conditions": ["C1", "C2", "C3", "C4", "C5"],
        "extra": [
            "Gets its data from the API: none is shipped inside the app.",
            "The 30 days for its User-Agent to be seen start when the pilot does.",
        ],
    },
]


def counts() -> dict[str, int]:
    return {status: sum(entry["status"] == status for entry in PERMISSIONS) for status in STATUSES}


def active() -> list[dict[str, Any]]:
    return [entry for entry in PERMISSIONS if entry["status"] == "Active"]


def public_record(entry: dict[str, Any]) -> dict[str, Any]:
    """An entry as published (page, Markdown, JSON): the contact's name only with consent."""
    record = {key: value for key, value in entry.items() if key not in ("contact", "contact_consent")}
    record["contact"] = entry["contact"] if entry.get("contact_consent") else None
    record["switching"] = bool(entry.get("user_agent")) and entry["user_agent"] != entry["assigned_user_agent"]
    record["conditions"] = [{"key": key, "name": CONDITIONS[key][0], "text": CONDITIONS[key][1]} for key in entry["conditions"]]
    return record


def register() -> dict[str, Any]:
    """The whole register as `/permissions.json` serves it."""
    return {
        "service": "Rone Arena API",
        "terms": "https://github.com/ridwaanhall/rone-arena-api/blob/main/HOSTED_API_TERMS.md",
        "contact": "hello@rone.dev",
        "counts": counts(),
        "statuses": STATUSES,
        "needs_permission": list(NEEDS_PERMISSION),
        "not_allowed": list(NOT_ALLOWED),
        "conditions": [{"key": key, "name": name, "text": text} for key, (name, text) in CONDITIONS.items()],
        "permissions": [public_record(entry) for entry in PERMISSIONS],
    }
