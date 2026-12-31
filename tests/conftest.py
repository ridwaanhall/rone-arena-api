"""Test environment setup.

app.core.config reads the environment at import time, so these must be set
before any test module imports the app. pytest imports conftest first, and
load_dotenv() does not override values already present in os.environ.

Without this the suite depends on the caller exporting the right flags, and
every request 503s when they forget.
"""

from __future__ import annotations

import os

# Exercise the fully-operational path unless a test overrides it.
os.environ.setdefault("IS_MAINTENANCE", "False")
os.environ.setdefault("IS_HIGH_TRAFFIC", "False")
# Off in production; the player endpoint tests need them on.
os.environ.setdefault("USE_GAME_SERVER", "True")

import pytest  # noqa: E402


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
