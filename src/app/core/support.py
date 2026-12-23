"""Ways to support the project: the one copy of the sponsor links, shared by both Arena sites.

Rone Arena's `/buckme` page and its `.md` twin read it, and so does Arena Academy, through
`GET /api/buckme` (`api_support` in `app/api/routers/root.py`), so a link is changed here and
nowhere else. The goal's figures live in `core/config.py` (`DONATION_*`), the tiers and the
sponsors in `core/sponsors.py`.
"""

from __future__ import annotations

REPOSITORY_URL = "https://github.com/ridwaanhall/rone-arena-api"

# Where to sponsor. In US dollars the tiers are sold on Buy Me a Coffee only (it can limit places), so its membership
# page comes first and is the main button; GitHub Sponsors takes simple support. Saweria and Sociabuzz take simple
# support in rupiah, never a tier: their terms rule out commercial payments (sponsors.RUPIAH_NOTE). Each pair has its own place.
LINKS: list[tuple[str, str]] = [
    ("Buy Me a Coffee", "https://buymeacoffee.com/ridwaanhall/membership"),
    ("GitHub Sponsors", "https://github.com/sponsors/ridwaanhall"),
    ("Saweria", "https://saweria.co/ridwaanhall"),
    ("Sociabuzz", "https://sociabuzz.com/ridwaanhall/support"),
]
RUPIAH_LINKS: frozenset[str] = frozenset({"Saweria", "Sociabuzz"})

# RoneAI's WhatsApp channel: one-way release notes and status for every RoneAI project. Followers cannot reply and
# admins cannot see their numbers, so every site offers it as updates, never as support. Served by GET /api/buckme
# ("updates"), so Arena Academy and rone.dev follow a change made here.
UPDATES: dict[str, str] = {"name": "RoneAI Updates", "url": "https://whatsapp.com/channel/0029VbBQnBf5a241SygI5Y3o"}

INTRO = "Rone Arena is free to use, funded by the community. Support buys no extra access."
# The approved public wording of where the money goes (also in HOSTED_API_TERMS.md).
FUNDING = "Money pays the services first, then the maintainer. The rest is saved for RoneAI projects."
# What each dollar platform is for, on /buckme and its twin.
WHERE = (
    "In US dollars, tiers are sold on Buy Me a Coffee, by the month or by the year (the price of 10 months). "
    "GitHub Sponsors is for simple support: once, or $10 a month."
)


def usd_links() -> list[tuple[str, str]]:
    return [(name, url) for name, url in LINKS if name not in RUPIAH_LINKS]


def rupiah_links() -> list[tuple[str, str]]:
    return [(name, url) for name, url in LINKS if name in RUPIAH_LINKS]


def payload() -> dict[str, object]:
    """The `data` of `GET /api/buckme`: the goal and its stages, the links, the tiers and the current sponsors."""
    from app.core import sponsors
    from app.core.config import DONATION_CURRENCY, DONATION_MIN, DONATION_NOW, DONATION_PERIOD, DONATION_SINCE, DONATION_STAGES, DONATION_TARGET

    return {
        "goal": {
            "now": DONATION_NOW,
            "target": DONATION_TARGET,
            "min": DONATION_MIN,
            "currency": DONATION_CURRENCY,
            "period": DONATION_PERIOD,
            "since": DONATION_SINCE,
            "stages": [{"amount": amount, "label": label} for amount, label in DONATION_STAGES],
        },
        # `kind` is kept for older readers: "monthly" for the dollar platforms, "once" for the rupiah ones.
        "links": [
            {
                "name": name,
                "url": url,
                "kind": "once" if name in RUPIAH_LINKS else "monthly",
                "currency": "IDR" if name in RUPIAH_LINKS else "USD",
            }
            for name, url in LINKS
        ],
        # Crypto wallets were removed; the empty list keeps older readers working.
        "wallets": [],
        "intro": INTRO,
        "funding": FUNDING,
        "rupiah": {"note": sponsors.RUPIAH_NOTE, "rate_url": sponsors.JISDOR_URL},
        "email": sponsors.EMAIL,
        **sponsors.payload(),
        "repository_url": REPOSITORY_URL,
        "updates": dict(UPDATES),
    }
