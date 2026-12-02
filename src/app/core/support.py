"""Ways to support the project: the one copy of the donation links and crypto wallets.

Rone Arena's `/support` page and its `.md` twin read it, and so does Arena Academy, through
`GET /api/support` (`api_support` in `app/api/routers/root.py`), so a link or address is changed
here and nowhere else. The goal's figures live in `core/config.py` (`DONATION_*`).

The wallets are the same ones listed on rone.dev/support-us. Their QR codes are
static SVGs in `public/images/support/`, drawn by `scripts/support_qr.py`; rerun
it whenever an address here changes (a test checks every wallet has its file).
"""

from __future__ import annotations

REPOSITORY_URL = "https://github.com/ridwaanhall/rone-arena-api"

# The first link is the monthly one (GitHub Sponsors); the rest are one-time. The page gives the first its own button.
LINKS: list[tuple[str, str]] = [
    ("GitHub Sponsors", "https://github.com/sponsors/ridwaanhall"),
    ("PayPal", "https://paypal.me/ridwaanhall"),
    ("Buy Me a Coffee", "https://buymeacoffee.com/ridwaanhall"),
    ("Saweria", "https://saweria.co/ridwaanhall"),
    ("Sociabuzz", "https://sociabuzz.com/ridwaanhall/support"),
]

# Ethereum and BNB Smart Chain share an address (both are EVM chains) but are listed
# apart, because a coin sent on one network does not arrive on the other.
WALLETS: list[dict[str, str]] = [
    {"slug": "bitcoin", "network": "Bitcoin", "ticker": "BTC", "address": "bc1qcmdmdpyp9fzvjuf0n5l63d0wahk2nyz3096n4n"},
    {"slug": "ethereum", "network": "Ethereum", "ticker": "ETH", "address": "0x45ff4BFb62550F03901AF4F55F24eD8F56D2f15F"},
    {"slug": "solana", "network": "Solana", "ticker": "SOL", "address": "Fxd4gbM4Fn6S1h8Tos9sfSo1a4XgmyTCY4ZqNLkhR9Lt"},
    {"slug": "bnb-smart-chain", "network": "BNB Smart Chain", "ticker": "BEP20", "address": "0x45ff4BFb62550F03901AF4F55F24eD8F56D2f15F"},
    {"slug": "tron", "network": "Tron", "ticker": "TRC20", "address": "TT7wAE2Ks6MLQCZdBauaanpBPZNfS2iM8n"},
]

# RoneAI's WhatsApp channel: one-way release notes and status for every RoneAI project. Followers cannot reply and
# admins cannot see their numbers, so every site offers it as updates, never as support. Served by GET /api/support
# ("updates"), so Arena Academy and rone.dev follow a change made here.
UPDATES: dict[str, str] = {"name": "RoneAI Updates", "url": "https://whatsapp.com/channel/0029VbBQnBf5a241SygI5Y3o"}

INTRO = "Rone Arena is free to use, with no key and no account. Support pays for hosting and the time spent keeping it running; it buys no extra access."
CRYPTO_NOTE = "Send only on the network named beside the address. A coin sent on another network, or to a mistyped address, cannot be recovered or refunded."


def payload() -> dict[str, object]:
    """The `data` of `GET /api/support`: the goal, the links (monthly first) and the wallets."""
    from app.core.config import DONATION_CURRENCY, DONATION_MIN, DONATION_NOW, DONATION_PERIOD, DONATION_SINCE, DONATION_TARGET

    return {
        "goal": {
            "now": DONATION_NOW,
            "target": DONATION_TARGET,
            "min": DONATION_MIN,
            "currency": DONATION_CURRENCY,
            "period": DONATION_PERIOD,
            "since": DONATION_SINCE,
        },
        "links": [{"name": name, "url": url, "kind": "monthly" if i == 0 else "once"} for i, (name, url) in enumerate(LINKS)],
        "wallets": [dict(wallet) for wallet in WALLETS],
        "intro": INTRO,
        "crypto_note": CRYPTO_NOTE,
        "repository_url": REPOSITORY_URL,
        "updates": dict(UPDATES),
    }


def address_groups(address: str) -> list[str]:
    """An address in groups of four, so a person can check it by eye against their wallet."""
    return [address[i : i + 4] for i in range(0, len(address), 4)]
