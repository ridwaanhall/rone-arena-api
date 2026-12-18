from __future__ import annotations

import copy
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.enums import FanArtChannelEnum, VideoChannelEnum
from app.core.security import UpstreamProvider
from app.main import app
from app.services import media
from app.services.media import (
    BANNER_FIELDS,
    FAN_ART_FIELDS,
    VIDEO_DETAIL_FIELDS,
    VIDEO_LIST_FIELDS,
    banner_target,
    fan_art_channel_id,
    fan_art_title,
    picture,
    video_channel_id,
)
from app.services.news import official_channel_ids

client = TestClient(app)

PAGE = {"code": 0, "message": "OK", "data": {"records": [], "total": 0}}
VIDEO = {
    "code": 0,
    "message": "OK",
    "data": {
        "records": [
            {
                "id": 3774724,
                "data": {"title": "Trailer", "kind": "video", "video": "abc", "body": '<p><img src="https://images.test/a.jpg"></p>'},
                "dynamic": {"views": 1},
            }
        ],
        "total": 1,
    },
}
FAN_ART = {
    "code": 0,
    "message": "OK",
    "data": {
        "records": [
            {
                "id": 2693586,
                "data": {
                    "title": "It's raining.\r\r\n\r\r\nMGL Artist: yo_kapz\ufffd",
                    "body": '<p><img src="//pictures.test/web/image_abc?w=2440&amp;h=2440&amp;c=fff" alt="" width="500"></p>'
                    '<p><img src="https://pictures.test/web/b.jpg?w=1080-1350-0d090a"></p>',
                    "cover": "//pictures.test/web/image_cover?w=10&h=10",
                    "author": {"name": "MGL", "avatar": "//pictures.test/web/avatar.png"},
                },
                "dynamic": {"views": 13823},
            }
        ],
        "total": 1,
    },
}
BANNERS = {
    "code": 0,
    "message": "OK",
    "data": {
        "records": [
            {"id": 1, "data": {"picture": "https://images.test/1.jpg", "url": "https://site.test/video/detail?channelid=9&videoid=3774724"}},
            {"id": 2, "data": {"picture": "https://images.test/2.jpg", "url": "https://site.test/news/articleldetail?newsid=3774759"}},
            {"id": 3, "data": {"picture": "https://images.test/3.jpg", "url": "https://shop.test/event"}},
        ],
        "total": 3,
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


def _fake(monkeypatch, answer: Any = PAGE) -> Upstream:
    fake = Upstream(answer)
    monkeypatch.setattr("app.services.source.request_json", fake)
    return fake


def _filter(payload: dict[str, Any], field: str, operator: str) -> dict[str, Any]:
    return next(item for item in payload["filters"] if item["field"] == field and item["operator"] == operator)


def _records(response) -> list[dict[str, Any]]:
    assert response.status_code == 200, response.text
    return response.json()["data"]["records"]


# ---------------------------------------------------------------- videos


def test_the_default_video_list_is_for_you_videos_as_the_video_page_asks(monkeypatch) -> None:
    fake = _fake(monkeypatch)

    assert client.get("/api/media/videos").status_code == 200

    payload = fake.payloads[0]
    assert _filter(payload, "channel", "hasAnyOf")["value"] == [video_channel_id(VideoChannelEnum.FOR_YOU)]
    assert {"field": "kind", "operator": "eq", "value": "video"} in payload["filters"]
    assert {"field": "title.(i18n)", "operator": "notEmpty"} in payload["filters"]
    assert [s["data"] for s in payload["sorts"]] == [{"field": "sort", "order": "desc"}, {"field": "start_time", "order": "desc"}]
    assert payload["fields"] == VIDEO_LIST_FIELDS
    assert payload["object"] == [UpstreamProvider.get_int("news_object")]


def test_video_and_fan_art_channels_are_distinct_from_each_other_and_from_news() -> None:
    ids = [video_channel_id(c) for c in VideoChannelEnum] + [fan_art_channel_id(c) for c in FanArtChannelEnum]
    assert len(set(ids)) == 10
    assert not set(ids) & set(official_channel_ids())


@pytest.mark.parametrize("channel", list(VideoChannelEnum))
def test_every_video_channel_queries_its_own_upstream_channel(monkeypatch, channel: VideoChannelEnum) -> None:
    fake = _fake(monkeypatch)
    assert client.get("/api/media/videos", params={"channel": channel.value}).status_code == 200
    assert _filter(fake.payloads[0], "channel", "hasAnyOf")["value"] == [video_channel_id(channel)]


def test_a_hero_filter_uses_the_heros_record_id(monkeypatch) -> None:
    fake = _fake(monkeypatch)
    monkeypatch.setattr(media, "require_hero_id", lambda hero, lang: 134 if hero == "dori" else 0)
    monkeypatch.setattr(media, "hero_record_id", lambda hero_id: 3771457 if hero_id == 134 else 0)

    params = {"hero": "dori", "search": "/trailer/", "tag": 5, "sort": "popular", "size": 3, "index": 2, "lang": "id"}
    assert client.get("/api/media/videos", params=params).status_code == 200

    payload = fake.payloads[0]
    assert _filter(payload, "hero", "hasAnyOf")["value"] == [3771457]
    assert _filter(payload, "tag", "hasAnyOf")["value"] == [5]
    assert _filter(payload, "title.(i18n)", "contain")["value"] == "trailer"
    assert payload["sorts"][0]["data"] == {"field": "dynamic.views", "order": "desc"}
    assert payload["pageSize"] == 3 and payload["pageIndex"] == 2
    assert fake.headers[0]["x-lang"] == "id"


def test_a_heros_record_id_comes_from_the_hero_list(monkeypatch) -> None:
    media.hero_record_id.cache_clear()
    answer = {"code": 0, "data": {"records": [{"id": 3771457, "data": {"hero_id": 134}}], "total": 1}}
    fake = _fake(monkeypatch, answer)

    assert media.hero_record_id(134) == 3771457
    assert {"field": "hero_id", "operator": "eq", "value": 134} in fake.payloads[0]["filters"]
    assert "id" in fake.payloads[0]["fields"]
    media.hero_record_id.cache_clear()


def test_a_video_is_looked_up_only_among_videos_of_the_video_page(monkeypatch) -> None:
    monkeypatch.setattr("app.core.images.USE_WSRV", True)
    fake = _fake(monkeypatch, VIDEO)

    record = _records(client.get("/api/media/videos/3774724"))[0]

    payload = fake.payloads[0]
    assert {"field": "id", "operator": "eq", "value": 3774724} in payload["filters"]
    assert {"field": "kind", "operator": "eq", "value": "video"} in payload["filters"]
    assert _filter(payload, "channel", "hasAnyOf")["value"] == [video_channel_id(c) for c in VideoChannelEnum]
    assert payload["fields"] == VIDEO_DETAIL_FIELDS
    assert not {"createdUser", "updatedUser", "caption"} & set(VIDEO_DETAIL_FIELDS)
    assert record["data"]["video"] == "abc"
    assert 'src="https://wsrv.nl/?url=https%3A%2F%2Fimages.test%2Fa.jpg"' in record["data"]["body"]


@pytest.mark.parametrize(("path", "code"), [("/api/media/videos/1", "VIDEO_NOT_FOUND"), ("/api/media/fan-art/1", "FAN_ART_NOT_FOUND")])
def test_an_unknown_post_is_404(monkeypatch, path: str, code: str) -> None:
    _fake(monkeypatch)

    response = client.get(path)

    assert response.status_code == 404
    assert response.json()["code"] == code
    assert response.headers["cache-control"] == "private"


# ---------------------------------------------------------------- fan art


def test_fan_art_lists_one_channel_with_named_fields(monkeypatch) -> None:
    fake = _fake(monkeypatch)

    assert client.get("/api/media/fan-art", params={"channel": "fun-corner", "sort": "popular"}).status_code == 200

    payload = fake.payloads[0]
    assert _filter(payload, "channel", "hasAnyOf")["value"] == [fan_art_channel_id(FanArtChannelEnum.FUN_CORNER)]
    assert payload["fields"] == FAN_ART_FIELDS
    assert payload["sorts"][0]["data"] == {"field": "dynamic.views", "order": "desc"}
    assert not any(item["field"] == "kind" for item in payload["filters"])


def test_fan_art_has_no_oldest_first_since_its_posts_carry_no_date(monkeypatch) -> None:
    fake = _fake(monkeypatch)
    assert client.get("/api/media/fan-art", params={"sort": "oldest"}).status_code == 422
    assert fake.payloads == []


def test_fan_art_pictures_replace_the_html_body(monkeypatch) -> None:
    monkeypatch.setattr("app.core.images.USE_WSRV", True)
    _fake(monkeypatch, FAN_ART)

    post = _records(client.get("/api/media/fan-art"))[0]["data"]

    assert "body" not in post and "text" not in post
    assert post["images"] == [
        {"url": "https://wsrv.nl/?url=https%3A%2F%2Fpictures.test%2Fweb%2Fimage_abc", "width": 2440, "height": 2440},
        {"url": "https://wsrv.nl/?url=https%3A%2F%2Fpictures.test%2Fweb%2Fb.jpg", "width": 1080, "height": 1350},
    ]
    assert post["title"] == "It's raining.\n\nMGL Artist: yo_kapz"
    assert post["cover"] == "https://wsrv.nl/?url=https%3A%2F%2Fpictures.test%2Fweb%2Fimage_cover"
    assert post["author"]["avatar"] == "https://wsrv.nl/?url=https%3A%2F%2Fpictures.test%2Fweb%2Favatar.png"


def test_a_fan_art_post_is_looked_up_only_in_the_fan_art_channels(monkeypatch) -> None:
    fake = _fake(monkeypatch, FAN_ART)

    post = _records(client.get("/api/media/fan-art/2693586"))[0]

    assert _filter(fake.payloads[0], "channel", "hasAnyOf")["value"] == [fan_art_channel_id(c) for c in FanArtChannelEnum]
    assert post["id"] == 2693586 and len(post["data"]["images"]) == 2


def test_the_cached_fan_art_answer_is_not_changed_by_answering(monkeypatch) -> None:
    shared = copy.deepcopy(FAN_ART)
    monkeypatch.setattr("app.services.news.post_source", lambda *args: shared)

    media.fetch_fan_art_post(2693586, "en")

    assert shared == FAN_ART


@pytest.mark.parametrize(
    ("url", "width", "height"),
    [("//p.test/image_a?w=2000&amp;h=1000&amp;c=d9c4c6", 2000, 1000), ("https://p.test/a.png?w=1080-1350-0d090a", 1080, 1350), ("https://p.test/a.png", None, None)],
)
def test_a_pictures_size_comes_from_its_query(monkeypatch, url: str, width: int | None, height: int | None) -> None:
    monkeypatch.setattr("app.core.images.USE_WSRV", False)
    shaped = picture(url)
    assert (shaped["width"], shaped["height"]) == (width, height)
    assert shaped["url"].startswith("https://p.test/") and "?" not in shaped["url"]


def test_a_picture_already_through_the_image_proxy_is_kept() -> None:
    proxied = "https://wsrv.nl/?url=https%3A%2F%2Fp.test%2Fa.jpg"
    assert picture(proxied)["url"] == proxied


def test_a_fan_art_title_keeps_its_text() -> None:
    assert fan_art_title("Mages \ufffdCan you?\r\n\r\n\r\nArtist: @x") == "Mages Can you?\n\nArtist: @x"
    assert fan_art_title(None) is None


# ---------------------------------------------------------------- banners


def test_banners_are_the_home_page_carousel_with_the_post_each_opens(monkeypatch) -> None:
    fake = _fake(monkeypatch, BANNERS)

    banners = _records(client.get("/api/media/banners", params={"lang": "id"}))

    payload = fake.payloads[0]
    assert payload["object"] == [UpstreamProvider.get_int("banner_object")]
    assert {"field": "picture.(i18n)", "operator": "notEmpty"} in payload["filters"]
    assert payload["fields"] == BANNER_FIELDS
    assert fake.headers[0]["x-lang"] == "id"
    assert [b["data"]["target"] for b in banners] == [
        {"type": "video", "id": 3774724, "path": "/api/media/videos/3774724"},
        {"type": "news", "id": 3774759, "path": "/api/news/3774759"},
        None,
    ]


@pytest.mark.parametrize("url", [None, "", "https://site.test/video/detail?videoid=abc", "not a url"])
def test_a_banner_without_a_post_has_no_target(url: Any) -> None:
    assert banner_target(url) is None


def test_media_answers_may_be_shared_by_caches(monkeypatch) -> None:
    _fake(monkeypatch, BANNERS)
    response = client.get("/api/media/banners")

    assert response.headers["cache-control"].startswith("public, max-age=300")
    assert response.headers["access-control-allow-origin"] == "*"


@pytest.mark.parametrize(
    ("path", "params"),
    [
        ("/api/media/videos", {"channel": "news"}),
        ("/api/media/videos", {"hero": "x" * 51}),
        ("/api/media/videos", {"tag": 0}),
        ("/api/media/fan-art", {"channel": "memes"}),
        ("/api/media/fan-art", {"search": "x" * 101}),
        ("/api/media/banners", {"lang": "xx"}),
    ],
)
def test_bad_options_are_refused_before_the_game_server_is_asked(monkeypatch, path: str, params: dict[str, Any]) -> None:
    fake = _fake(monkeypatch)

    response = client.get(path, params=params)

    assert response.status_code == 422
    assert fake.payloads == []
