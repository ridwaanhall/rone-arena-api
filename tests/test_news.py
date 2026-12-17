from __future__ import annotations

import copy
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.enums import NewsChannelEnum
from app.core.security import UpstreamProvider
from app.main import app
from app.services import news
from app.services.news import DETAIL_FIELDS, LIST_FIELDS, channel_id, official_channel_ids, search_text

client = TestClient(app)

PAGE = {"code": 0, "message": "OK", "data": {"records": [], "total": 0}}
ARTICLE = {
    "code": 0,
    "message": "OK",
    "data": {
        "records": [
            {
                "id": 3774759,
                "data": {
                    "title": "2.2.38 PATCH NOTES",
                    "kind": "article",
                    "body": '<p>Hi</p><img class="x" src="https://images.test/web/a.jpg?x=1&amp;y=2"><img src="https://images.test/b.png">',
                },
                "dynamic": {"views": 1},
            }
        ],
        "total": 1,
    },
}


class Upstream:
    """Stand-in for the game server: records each query and answers from a script."""

    def __init__(self, answer: Any) -> None:
        self.answer = answer
        self.payloads: list[dict[str, Any]] = []
        self.headers: list[dict[str, str]] = []

    def __call__(self, **kwargs: Any) -> Any:
        self.payloads.append(kwargs["payload"])
        self.headers.append(kwargs["headers"])
        return copy.deepcopy(self.answer)


@pytest.fixture
def upstream(monkeypatch) -> Upstream:
    fake = Upstream(PAGE)
    monkeypatch.setattr("app.services.source.request_json", fake)
    return fake


def _filter(payload: dict[str, Any], field: str, operator: str) -> dict[str, Any]:
    return next(item for item in payload["filters"] if item["field"] == field and item["operator"] == operator)


def test_the_default_list_is_the_for_you_channel_as_the_news_page_asks_for_it(upstream: Upstream) -> None:
    response = client.get("/api/news")

    assert response.status_code == 200
    payload = upstream.payloads[0]
    assert payload["pageSize"] == 20 and payload["pageIndex"] == 1
    assert _filter(payload, "channel", "hasAnyOf")["value"] == [channel_id(NewsChannelEnum.FOR_YOU)]
    assert _filter(payload, "title.(i18n)", "contain")["value"] == "/.*/"
    assert {"field": "title.(i18n)", "operator": "notEmpty"} in payload["filters"]
    assert [s["data"] for s in payload["sorts"]] == [{"field": "sort", "order": "desc"}, {"field": "start_time", "order": "desc"}]
    assert payload["fields"] == LIST_FIELDS
    assert payload["object"] == [UpstreamProvider.get_int("news_object")]


@pytest.mark.parametrize("channel", list(NewsChannelEnum))
def test_every_channel_queries_its_own_upstream_channel(upstream: Upstream, channel: NewsChannelEnum) -> None:
    assert client.get("/api/news", params={"channel": channel.value}).status_code == 200
    assert _filter(upstream.payloads[0], "channel", "hasAnyOf")["value"] == [channel_id(channel)]


def test_the_five_channels_are_distinct() -> None:
    assert len(set(official_channel_ids())) == len(NewsChannelEnum) == 5


def test_search_tag_sort_page_and_language_reach_the_query(upstream: Upstream) -> None:
    params = {"channel": "patch", "search": "  punishment ", "tag": 2694030, "sort": "popular", "size": 5, "index": 3, "lang": "id"}
    assert client.get("/api/news", params=params).status_code == 200

    payload = upstream.payloads[0]
    assert _filter(payload, "title.(i18n)", "contain")["value"] == "punishment"
    assert _filter(payload, "tag", "hasAnyOf")["value"] == [2694030]
    assert payload["sorts"][0]["data"] == {"field": "dynamic.views", "order": "desc"}
    assert payload["pageSize"] == 5 and payload["pageIndex"] == 3
    assert upstream.headers[0]["x-lang"] == "id"


def test_oldest_first(upstream: Upstream) -> None:
    client.get("/api/news", params={"sort": "oldest"})
    assert [s["data"] for s in upstream.payloads[0]["sorts"]] == [{"field": "start_time", "order": "asc"}]


@pytest.mark.parametrize(
    ("raw", "sent"),
    [("/(a+)+$/", "(a+)+$"), ("/.*/", ".*"), ("2.2.38", "2.2.38"), ("Cheating(2026", "Cheating(2026"), ("//", None), ("   ", None)],
)
def test_search_is_always_plain_text_never_a_pattern_for_the_game_server(raw: str, sent: str | None) -> None:
    # The source runs a value wrapped in slashes as a regular expression; callers only ever search text.
    assert search_text(raw) == sent


def test_a_search_of_only_slashes_lists_everything(upstream: Upstream) -> None:
    client.get("/api/news", params={"search": "//"})
    assert _filter(upstream.payloads[0], "title.(i18n)", "contain")["value"] == "/.*/"


@pytest.mark.parametrize(
    "params",
    [{"channel": "community"}, {"sort": "views"}, {"tag": 0}, {"size": 0}, {"index": 0}, {"search": "x" * 101}, {"lang": "xx"}],
)
def test_bad_options_are_refused_before_the_game_server_is_asked(upstream: Upstream, params: dict[str, Any]) -> None:
    response = client.get("/api/news", params=params)

    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR"
    assert upstream.payloads == []


def test_an_article_is_looked_up_only_in_the_official_channels_with_named_fields(monkeypatch) -> None:
    fake = Upstream(ARTICLE)
    monkeypatch.setattr("app.services.source.request_json", fake)

    response = client.get("/api/news/3774759")

    assert response.status_code == 200
    payload = fake.payloads[0]
    assert {"field": "id", "operator": "eq", "value": 3774759} in payload["filters"]
    assert _filter(payload, "channel", "hasAnyOf")["value"] == official_channel_ids()
    # Named fields keep the source's staff user names and internal captions out of the answer.
    assert payload["fields"] == DETAIL_FIELDS
    assert not {"createdUser", "updatedUser", "caption"} & set(DETAIL_FIELDS)


def test_images_in_an_article_body_go_through_the_image_proxy(monkeypatch) -> None:
    monkeypatch.setattr("app.core.images.USE_WSRV", True)
    monkeypatch.setattr("app.services.source.request_json", Upstream(ARTICLE))

    body = client.get("/api/news/3774759").json()["data"]["records"][0]["data"]["body"]

    assert '<img class="x" src="https://wsrv.nl/?url=https%3A%2F%2Fimages.test%2Fweb%2Fa.jpg%3Fx%3D1%26y%3D2">' in body
    assert 'src="https://wsrv.nl/?url=https%3A%2F%2Fimages.test%2Fb.png"' in body
    assert body.startswith("<p>Hi</p>")


def test_the_cached_article_is_not_changed_by_answering(monkeypatch) -> None:
    # Cached answers are shared between callers (`core/upstream_cache.py`); the body is rewritten on a copy.
    monkeypatch.setattr("app.core.images.USE_WSRV", True)
    shared = copy.deepcopy(ARTICLE)
    monkeypatch.setattr(news, "post_source", lambda *args: shared)

    news.fetch_news_detail(3774759, "en")

    assert shared == ARTICLE


@pytest.mark.parametrize("answer", [PAGE, {"code": 0, "message": "OK", "data": {"records": None, "total": 0}}])
def test_an_unknown_or_community_article_is_404(monkeypatch, answer: dict[str, Any]) -> None:
    monkeypatch.setattr("app.services.source.request_json", Upstream(answer))

    response = client.get("/api/news/2688523")

    assert response.status_code == 404
    assert response.json()["code"] == "NEWS_NOT_FOUND"
    assert response.headers["cache-control"] == "private"


def test_news_answers_may_be_shared_by_caches(upstream: Upstream) -> None:
    response = client.get("/api/news", params={"channel": "events"})

    assert response.headers["cache-control"].startswith("public, max-age=300")
    assert response.headers["access-control-allow-origin"] == "*"
    assert "etag" in response.headers
