"""Keep the last good hero and academy answers in R2, shared by every Worker copy, for when the game's server refuses us.

`upstream_cache` holds answers in memory, so each Worker copy has its own 32 and a new copy starts with none: on
30 Dec 2026 the game's firewall blocked us and most hero data went dark within minutes. R2 outlives the copies.

It must stay inside R2's free plan (1 million writes and 10 million reads a month, shared with the account's other
buckets), and up to about 250,000 hero and academy requests a day reach the Worker. So:

- the store is read only when the game's server refuses or fails, never to save a request;
- only one good answer in ``1 / SAVE_CHANCE`` is considered for saving. That alone caps writes at a tenth of the
  requests, whatever callers ask for; an answer asked for often is still saved within minutes;
- an answer stored less than ``SAVE_EVERY_SECONDS`` ago is not written again.

The bucket deletes old objects by itself (a lifecycle rule), so nothing here does. Only the Worker has the binding;
elsewhere, and in previews, there is no store. An R2 error is never passed on: the caller gets what it would have got.
"""
from __future__ import annotations

import hashlib
import json
import random
import sys
from collections.abc import Callable, Hashable
from time import time
from typing import Any

BINDING = "ANSWERS"
SAVE_CHANCE = 0.1
SAVE_EVERY_SECONDS = 24 * 3600
# Raise the version when the shape of the answers changes, so an old one is never served as new.
PREFIX = "v1/"


def _name(key: Hashable) -> str:
    # Hashed: the key holds the upstream path, which stays out of anything stored or listed.
    return PREFIX + hashlib.sha256(repr(key).encode()).hexdigest() + ".json"


class AnswerStore:
    def __init__(
        self,
        bucket: Callable[[], Any],
        *,
        wait: Callable[[Any], Any],
        now: Callable[[], float] = time,
        # From the system, not a seed: a seed made at deploy would be the same in every Worker copy.
        roll: Callable[[], float] = random.SystemRandom().random,
    ) -> None:
        self._bucket = bucket
        self._wait = wait
        self._now = now
        self._roll = roll

    def save(self, key: Hashable, value: Any) -> None:
        if self._roll() >= SAVE_CHANCE:
            return
        name = _name(key)
        try:
            bucket = self._bucket()
            if not bucket:
                return
            stored = self._wait(bucket.head(name))
            # `not`, not `is None`: a JavaScript null is its own falsy object in Pyodide.
            if not stored or self._now() - stored.uploaded.getTime() / 1000 >= SAVE_EVERY_SECONDS:
                self._wait(bucket.put(name, json.dumps(value, ensure_ascii=False, separators=(",", ":"))))
        except Exception as error:
            print(f"answer store: not saved: {error!r}")

    def load(self, key: Hashable) -> Any | None:
        try:
            bucket = self._bucket()
            if not bucket:
                return None
            stored = self._wait(bucket.get(_name(key)))
            return json.loads(self._wait(stored.text())) if stored else None
        except Exception as error:
            print(f"answer store: not read: {error!r}")
            return None


def _worker_bucket() -> Any | None:
    from workers import env

    return getattr(env, BINDING, None)


def _worker_wait(promise: Any) -> Any:
    from pyodide.ffi import run_sync

    return run_sync(promise)


def worker_store() -> AnswerStore | None:
    """The store on the Cloudflare Worker, None elsewhere.

    Called at import, which the Worker snapshots at deploy, so the bucket itself is only looked up when it is used.
    """
    return AnswerStore(_worker_bucket, wait=_worker_wait) if sys.platform == "emscripten" else None
