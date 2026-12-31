"""Test environment setup.

app.core.config reads the environment at import time, so these must be set
before any test module imports the app. pytest imports conftest first, and
load_dotenv() does not override values already present in os.environ.

Without this the suite depends on the caller exporting the right flags, and
every request 503s when they forget.
"""

from __future__ import annotations

import os
import secrets
import socket

from dotenv import load_dotenv

# The owner's .env has the real key. Anywhere else a random one is enough, see `_lock_made_up_addresses`.
load_dotenv()
if not os.environ.get("ADDRESS_KEY"):
    os.environ["ADDRESS_KEY"] = secrets.token_hex(32)
# Exercise the fully-operational path unless a test overrides it.
os.environ.setdefault("IS_MAINTENANCE", "False")
os.environ.setdefault("IS_HIGH_TRAFFIC", "False")
# As on the owner's computer: pictures of this site get a local address, which the image proxy leaves alone.
os.environ.setdefault("DEBUG", "True")
# Off in production; the player endpoint tests need them on.
os.environ.setdefault("USE_GAME_SERVER", "True")

if os.environ.get("LIVE_UPSTREAM") != "1":

    def _no_network(host: object, *_: object, **__: object) -> list:
        raise OSError("Tests do not use the network: fake the answer, or set LIVE_UPSTREAM=1")

    # Two tests once called the game's server on every run without anyone noticing.
    socket.getaddrinfo = _no_network

import pytest  # noqa: E402

from app.core import security  # noqa: E402


def _opens_our_tokens() -> bool:
    try:
        security.CryptoManager(security.ADDRESS_KEY).decrypt(security.BasePathProvider.RONE_DEV_KEY)
    except Exception:  # noqa: BLE001 - any failure means another key
        return False
    return True


HAS_REAL_KEY = _opens_our_tokens()


def _lock_made_up_addresses() -> None:
    """Without the real key (GitHub's runs, a fork), every stored address becomes a made-up one that the key at hand opens.

    The tests then go through the same code, and no secret has to leave the owner's computer. Each value is different,
    so mixing two up still fails.
    """
    manager = security.CryptoManager(security.ADDRESS_KEY)
    for provider in (security.BasePathProvider, security.BaseUserPathProvider, security.EsportsSourceProvider):
        for name, token in vars(provider).copy().items():
            if isinstance(token, bytes):
                host = name.lower().replace("_", "-")
                setattr(provider, name, manager.encrypt(f"https://{host}.test" if provider is security.EsportsSourceProvider else f"/{host}"))
    tokens = security.UpstreamProvider.TOKENS
    for number, name in enumerate(tokens, 7_000_001):
        tokens[name] = manager.encrypt(f"https://{name.replace('_', '-')}.test" if name.endswith("_base") else str(number))


if not HAS_REAL_KEY:
    _lock_made_up_addresses()


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "real_key: reads the stored addresses themselves, so it runs only where the real ADDRESS_KEY is")


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        if not HAS_REAL_KEY and item.get_closest_marker("real_key"):
            item.add_marker(pytest.mark.skip(reason="needs the real ADDRESS_KEY"))


@pytest.fixture(autouse=True)
def _no_github(monkeypatch):
    """Keep /whats-new off the network; tests that need GitHub data replace this again."""
    from app.web import releases

    releases.clear_cache()
    monkeypatch.setattr(releases, "fetch_github", lambda: [])
    yield
    releases.clear_cache()


@pytest.fixture(autouse=True)
def _empty_upstream_cache():
    """Each test sees the game's server afresh: no answer kept from another test."""
    from app.core.upstream_cache import upstream_cache

    upstream_cache.clear()
    yield
    upstream_cache.clear()


@pytest.fixture(autouse=True)
def _no_paused_hosts():
    """No test inherits another's block on the game's server."""
    from app.core import http

    http.clear_blocks()
    yield
    http.clear_blocks()


@pytest.fixture(autouse=True)
def _empty_account_cache():
    """No test is answered with another's player data."""
    from app.core.account_cache import account_cache

    account_cache.clear()
    yield
    account_cache.clear()
