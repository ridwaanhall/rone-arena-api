"""Reuse a player's own data for a minute, so a signed-in page does not ask the game's server again on every reload.

In Dec 2026 `/api/user/info`, `stats` and `season` sent 16,644 uncached calls to the game's server in one hour, and it
then blocked the host. Player data is private, so this is kept apart from `upstream_cache`:

- an entry belongs to one token (only its SHA-256 is held), so one caller can never be given another's answer;
- it is reused for ``FRESH_SECONDS`` and never served after that, block or no block;
- a call that changes the account (privacy settings, logout) calls ``forget`` for its token;
- only good answers (``code == 0``) are kept, at most ``MAX_ENTRIES`` of them.

State lives in the process: each Worker copy has its own, and nothing here reaches a shared or public cache (answers
under `/api/user` are sent ``Cache-Control: private``). Cached answers are shared objects: treat them as read-only.
"""
from __future__ import annotations

import hashlib
import sys
from collections import OrderedDict
from collections.abc import Callable, Hashable
from threading import Lock
from time import monotonic
from typing import Any

FRESH_SECONDS = 60
# A Worker copy has 128 MB in all; a long-lived server can hold more.
MAX_ENTRIES = 64 if sys.platform == "emscripten" else 2048


class AccountCache:
    def __init__(self, *, max_entries: int = MAX_ENTRIES) -> None:
        self.max_entries = max_entries
        self._entries: OrderedDict[tuple[bytes, Hashable], tuple[float, Any]] = OrderedDict()
        self._changes = 0
        self._lock = Lock()

    @staticmethod
    def _account(token: str) -> bytes:
        return hashlib.sha256(token.encode()).digest()

    def get(self, token: str, question: Hashable, load: Callable[[], Any]) -> Any:
        """This account's answer to ``question``: the kept one while it is under a minute old, else ``load()``."""
        key = (self._account(token), question)
        with self._lock:
            entry = self._entries.get(key)
            if entry is not None and monotonic() - entry[0] < FRESH_SECONDS:
                return entry[1]
            self._entries.pop(key, None)
            changes = self._changes
        value = load()
        if isinstance(value, dict) and value.get("code") == 0:
            with self._lock:
                # An account changed while this was on its way: the answer may be from before the change.
                if changes == self._changes:
                    self._entries[key] = (monotonic(), value)
                    while len(self._entries) > self.max_entries:
                        self._entries.popitem(last=False)
        return value

    def forget(self, token: str) -> None:
        """Drop everything kept for this account."""
        account = self._account(token)
        with self._lock:
            self._changes += 1
            for key in [key for key in self._entries if key[0] == account]:
                del self._entries[key]

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()

    def __len__(self) -> int:
        return len(self._entries)


account_cache = AccountCache()
