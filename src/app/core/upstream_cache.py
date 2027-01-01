"""Keep hero and academy answers on the server, and fall back on them when the game's server blocks us.

Every hero and academy endpoint used to call the game's server on every request. Hosting providers send all of
that from a few addresses, and the game's firewall blocks an address that asks too often (an HTML 405, reported as
429 ``UPSTREAM_RATE_LIMITED`` by `core/http.py`). In Nov 2026 it blocked the backup host's address for most of a day.

So `services/source.post_source` and the academy ratings go through `upstream_cache`:

- an answer is reused for ``FRESH_SECONDS`` (the data changes a few times a day at most);
- when the game's server refuses (429) or fails (5xx), the last good answer is served for up to ``STALE_SECONDS``;
- after a 429, the game's server is left alone for ``BLOCK_BACKOFF_SECONDS`` while stale answers exist, since every
  extra request from a blocked address keeps the block going;
- at most ``MAX_ENTRIES`` answers are kept, the least recently used dropped first.

Behind the memory sits `core/answer_store.py` (R2, on the Worker only): the last resort when the game's server refuses
and this copy has no answer of its own.

State lives in the process: a local run shares it between all callers, each Worker copy has its own
(the Worker also keeps finished answers in Cloudflare's edge cache, `core/fallback.py`). Cached answers are shared
objects: callers must treat them as read-only.
"""
from __future__ import annotations

import sys
from collections import OrderedDict
from collections.abc import Callable, Hashable
from contextvars import ContextVar
from threading import Lock
from time import monotonic, time
from typing import Any

from app.core.answer_store import AnswerStore, worker_store
from app.core.exceptions import AppError

FRESH_SECONDS = 600
STALE_SECONDS = 24 * 3600
BLOCK_BACKOFF_SECONDS = 60
# A Worker copy has 128 MB in all; a long-lived server can hold more.
MAX_ENTRIES = 32 if sys.platform == "emscripten" else 512

# `PublicCacheHeaders` puts a fresh list here per request and reports a stale answer as a header. A list, not a
# flag: sync routes run in a thread with a copy of the context, where setting a ContextVar would not reach the
# middleware, but appending to the same list does.
_stale_marks: ContextVar[list[bool] | None] = ContextVar("upstream_stale_marks", default=None)
_source_times: ContextVar[list[float] | None] = ContextVar("source_times", default=None)


def track_times():
    times: list[float] = []
    return times, _source_times.set(times)


def stop_times(token: Any) -> None:
    _source_times.reset(token)


def _observed(value: Any, fetched: float) -> Any:
    times = _source_times.get()
    if times is not None:
        times.append(fetched)
    return value


def track_stale() -> tuple[list[bool], Any]:
    """Start watching the current request; returns the marks list and the token to reset with."""
    marks: list[bool] = []
    return marks, _stale_marks.set(marks)


def stop_tracking(token: Any) -> None:
    _stale_marks.reset(token)


def _mark_stale() -> None:
    marks = _stale_marks.get()
    if marks is not None:
        marks.append(True)


def _is_upstream_failure(error: AppError) -> bool:
    """A refusal or failure of the game's server that an older answer can stand in for."""
    return error.status_code == 429 or error.status_code >= 500


def _is_good_answer(value: Any) -> bool:
    # The game's server reports some errors with HTTP 200 and a non-zero `code`; never keep those.
    return not (isinstance(value, dict) and value.get("code") not in (None, 0))


class UpstreamCache:
    def __init__(
        self,
        *,
        fresh_seconds: float = FRESH_SECONDS,
        stale_seconds: float = STALE_SECONDS,
        backoff_seconds: float = BLOCK_BACKOFF_SECONDS,
        max_entries: int = MAX_ENTRIES,
        clock: Callable[[], float] = monotonic,
        store: AnswerStore | None = None,
    ) -> None:
        self.fresh_seconds = fresh_seconds
        self.stale_seconds = stale_seconds
        self.backoff_seconds = backoff_seconds
        self.max_entries = max_entries
        self._clock = clock
        self._store_behind = store
        self._entries: OrderedDict[Hashable, tuple[float, Any, float]] = OrderedDict()
        self._blocked_until = 0.0
        self._lock = Lock()

    def _lookup(self, key: Hashable) -> tuple[float, Any, float] | None:
        with self._lock:
            entry = self._entries.get(key)
            if entry is not None:
                self._entries.move_to_end(key)
            return entry

    def _keep(self, key: Hashable, value: Any, *, age: float = 0.0, fetched: float = 0) -> None:
        with self._lock:
            self._entries[key] = (self._clock() - age, value, fetched)
            self._entries.move_to_end(key)
            while len(self._entries) > self.max_entries:
                self._entries.popitem(last=False)

    def get(self, key: Hashable, load: Callable[[], Any]) -> Any:
        """The answer for ``key``: cached while fresh, else ``load()``, else a stale copy if the game's server fails."""
        now = self._clock()
        entry = self._lookup(key)
        age = now - entry[0] if entry is not None else None
        if entry is not None and age < self.fresh_seconds:
            return _observed(entry[1], entry[2])
        usable_stale = entry is not None and age < self.stale_seconds
        if usable_stale and now < self._blocked_until:
            _mark_stale()
            return _observed(entry[1], entry[2])
        try:
            value = load()
        except AppError as error:
            if error.status_code == 429:
                self._blocked_until = self._clock() + self.backoff_seconds
            if usable_stale and _is_upstream_failure(error):
                _mark_stale()
                return _observed(entry[1], entry[2])
            if self._store_behind is not None and _is_upstream_failure(error):
                stored = self._store_behind.load(key)
                if stored is not None:
                    # Kept as an old answer: it is served during the block, and the game's server is asked after it.
                    self._keep(key, stored, age=self.fresh_seconds)
                    _mark_stale()
                    return _observed(stored, 0)
            raise
        if _is_good_answer(value):
            fetched = time()
            self._keep(key, value, fetched=fetched)
            if self._store_behind is not None:
                self._store_behind.save(key, value)
            return _observed(value, fetched)
        return value

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()
            self._blocked_until = 0.0

    def __len__(self) -> int:
        return len(self._entries)


upstream_cache = UpstreamCache(store=worker_store())
