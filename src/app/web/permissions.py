"""Written permissions to use the hosted Rone Arena API commercially: shown on `/permissions`.

The hosted terms (`HOSTED_API_TERMS.md`, "Use: free, and not for profit") make every commercial use need
written permission from RoneAI, and say every permission is listed here. Free, not-for-profit use needs no
permission and is not listed. This register covers the Rone Arena API only.

Rules for an entry (tests enforce them):

- `ref` is `P-YYYY-NNN`, unique, never reused; a withdrawn or ended permission keeps its entry and its status.
- Nothing private: no email address, phone number or traffic figure in any field. Those stay in the owner's
  own records.
- `contact` is a person's name and is personal data (Indonesia's Law 27/2022): set it only once that person has
  agreed, together with `contact_consent: True`. Until then the holder is shown by business or project name.
- `user_agent` is the User-Agent the holder sends (condition C3), or None while it is not registered.
- `conditions` are keys of `CONDITIONS`; `extra` holds any condition agreed for this permission only.
"""

from __future__ import annotations

from typing import Any

# The standard conditions every permission carries, in the order the emails list them.
CONDITIONS: dict[str, tuple[str, str]] = {
    "C1": ("Credit", "Shows \"Data from Rone Arena API. Game data © Moonton.\" with a link to arena.rone.dev on every page that shows the data."),
    "C2": ("Rate limit", "Stays under 50 requests every 10 seconds per IP on arena.rone.dev; going over blocks the address for 10 seconds."),
    "C3": ("Identifies itself", "Sends the registered User-Agent, with a way to reach the holder."),
    "C4": ("Public data only", "Uses no player or account endpoints."),
    "C5": ("No reselling", "Does not resell the data or access to the API."),
}

STATUSES = ("Active", "Withdrawn", "Ended")

ENDS_UNTIL_PLANS = "Until paid plans open, with at least 30 days' notice"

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
        "user_agent": "KedaiPabz-MLBB-Arena/1.0",
        "granted": "2026-12-02",
        "ends": ENDS_UNTIL_PLANS,
        "conditions": ["C1", "C2", "C3", "C4", "C5"],
        "extra": [],
    },
    {
        "ref": "P-2026-002",
        "status": "Active",
        "project": "MLA",
        "url": "https://mla-da1.pages.dev",
        "holder": "MLA",
        "contact": None,
        "contact_consent": False,
        "country": "Cambodia",
        "scope": "Display ads and a diamond top-up partner link on a Khmer companion site that syncs data on a schedule.",
        "user_agent": None,
        "granted": "2026-12-02",
        "ends": ENDS_UNTIL_PLANS,
        "conditions": ["C1", "C2", "C3", "C4", "C5"],
        "extra": [],
    },
]


def active() -> list[dict[str, Any]]:
    return [entry for entry in PERMISSIONS if entry["status"] == "Active"]


def public_record(entry: dict[str, Any]) -> dict[str, Any]:
    """An entry as published (page, Markdown, JSON): the contact's name only with consent."""
    record = {key: value for key, value in entry.items() if key not in ("contact", "contact_consent")}
    record["contact"] = entry["contact"] if entry.get("contact_consent") else None
    record["conditions"] = [{"key": key, "name": CONDITIONS[key][0], "text": CONDITIONS[key][1]} for key in entry["conditions"]]
    return record


def register() -> dict[str, Any]:
    """The whole register as `/permissions.json` serves it."""
    return {
        "service": "Rone Arena API",
        "terms": "https://github.com/ridwaanhall/rone-arena-api/blob/main/HOSTED_API_TERMS.md",
        "contact": "hello@rone.dev",
        "active": len(active()),
        "permissions": [public_record(entry) for entry in PERMISSIONS],
    }
