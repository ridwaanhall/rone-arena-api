"""Answers kept in R2: written rarely, read only when the game's server refuses us."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from app.core.answer_store import SAVE_EVERY_SECONDS, AnswerStore
from app.core.exceptions import AppError
from app.core.upstream_cache import UpstreamCache

BLOCKED = AppError(status_code=429, code="UPSTREAM_RATE_LIMITED", message="limited")
NOT_FOUND = AppError(status_code=404, code="UPSTREAM_REQUEST_FAILED", message="missing")
ANSWER = {"code": 0, "data": {"name": "\u65e5"}}
KEY = ("source", "/secret-path", "123", "{}", "en")


class Bucket:
    """An R2 bucket binding: the three calls the store makes, counted."""

    def __init__(self) -> None:
        self.objects: dict[str, tuple[str, float]] = {}
        self.calls: list[str] = []
        self.now = 1_000_000.0

    def _object(self, key: str):
        if key not in self.objects:
            return None
        text, uploaded = self.objects[key]
        return SimpleNamespace(text=lambda: text, uploaded=SimpleNamespace(getTime=lambda: uploaded * 1000))

    def head(self, key: str):
        self.calls.append("head")
        return self._object(key)

    def get(self, key: str):
        self.calls.append("get")
        return self._object(key)

    def put(self, key: str, text: str) -> None:
        self.calls.append("put")
        self.objects[key] = (text, self.now)


def _store(bucket: object, *, roll: float = 0.0) -> AnswerStore:
    return AnswerStore(lambda: bucket, wait=lambda value: value, now=lambda: bucket.now, roll=lambda: roll)


def _refuse() -> object:
    raise BLOCKED


def test_a_new_copy_answers_from_the_store_while_the_game_server_refuses() -> None:
    bucket = Bucket()
    UpstreamCache(store=_store(bucket)).get(KEY, lambda: ANSWER)

    another_copy = UpstreamCache(store=_store(bucket))

    assert another_copy.get(KEY, _refuse) == ANSWER


def test_a_block_reads_the_store_once_per_answer() -> None:
    bucket = Bucket()
    _store(bucket).save(KEY, ANSWER)
    bucket.calls.clear()
    cache = UpstreamCache(store=_store(bucket))

    for _ in range(3):
        assert cache.get(KEY, _refuse) == ANSWER

    assert bucket.calls == ["get"]


def test_the_game_server_is_asked_again_once_the_pause_is_over() -> None:
    now = [1000.0]
    bucket = Bucket()
    _store(bucket).save(KEY, {"code": 0, "data": "old"})
    cache = UpstreamCache(store=_store(bucket), clock=lambda: now[0])
    cache.get(KEY, _refuse)

    now[0] += 61

    assert cache.get(KEY, lambda: ANSWER) == ANSWER


def test_the_store_is_not_read_while_the_game_server_answers() -> None:
    bucket = Bucket()
    UpstreamCache(store=_store(bucket)).get(KEY, lambda: ANSWER)

    assert "get" not in bucket.calls


def test_an_answer_never_stored_reports_the_refusal() -> None:
    with pytest.raises(AppError) as caught:
        UpstreamCache(store=_store(Bucket())).get(KEY, _refuse)
    assert caught.value.status_code == 429


def test_a_client_error_is_not_covered_up() -> None:
    bucket = Bucket()
    _store(bucket).save(KEY, ANSWER)

    def missing() -> object:
        raise NOT_FOUND

    with pytest.raises(AppError) as caught:
        UpstreamCache(store=_store(bucket)).get(KEY, missing)
    assert caught.value.status_code == 404


def test_error_answers_are_never_stored() -> None:
    bucket = Bucket()
    UpstreamCache(store=_store(bucket)).get(KEY, lambda: {"code": 1, "data": None})
    assert bucket.objects == {}


def test_most_answers_cost_no_r2_operation() -> None:
    # R2's free plan has 1 million writes a month; only about one answer in ten is considered.
    bucket = Bucket()
    _store(bucket, roll=0.5).save(KEY, ANSWER)
    assert bucket.calls == []


def test_a_recent_copy_is_not_written_again() -> None:
    bucket = Bucket()
    store = _store(bucket)
    store.save(KEY, ANSWER)
    bucket.now += SAVE_EVERY_SECONDS - 1
    store.save(KEY, ANSWER)
    assert bucket.calls.count("put") == 1

    bucket.now += 2
    store.save(KEY, ANSWER)
    assert bucket.calls.count("put") == 2


def test_object_names_do_not_show_the_upstream_path() -> None:
    bucket = Bucket()
    _store(bucket).save(KEY, ANSWER)
    ((name, (text, _)),) = bucket.objects.items()
    assert "secret-path" not in name
    assert json.loads(text) == ANSWER


def test_a_failing_bucket_never_breaks_an_answer() -> None:
    class Broken:
        now = 0.0

        def head(self, key: str):
            raise RuntimeError("R2 is down")

        get = put = head

    cache = UpstreamCache(store=_store(Broken()))
    assert cache.get(KEY, lambda: ANSWER) == ANSWER
    with pytest.raises(AppError) as caught:
        UpstreamCache(store=_store(Broken())).get(KEY, _refuse)
    assert caught.value.status_code == 429


def test_without_a_bucket_nothing_changes() -> None:
    # Previews have no binding.
    cache = UpstreamCache(store=AnswerStore(lambda: None, wait=lambda value: value, roll=lambda: 0.0))
    assert cache.get(KEY, lambda: ANSWER) == ANSWER
    with pytest.raises(AppError):
        UpstreamCache(store=AnswerStore(lambda: None, wait=lambda value: value)).get(KEY, _refuse)


def test_a_damaged_object_counts_as_missing() -> None:
    bucket = Bucket()
    store = _store(bucket)
    store.save(KEY, ANSWER)
    bucket.objects = {name: ("{not json", 0.0) for name in bucket.objects}
    assert store.load(KEY) is None
