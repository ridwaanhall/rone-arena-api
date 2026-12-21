from __future__ import annotations

import copy
import json
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.images import wsrv_url
from app.core.security import UpstreamProvider
from app.main import app
from app.services import lore

client = TestClient(app)

IMG = "//images.test/web/admin/image/abc.jpg?w=690-388-060320"
IMG_URL = wsrv_url("https://images.test/web/admin/image/abc.jpg")

STORY = {
    "status": "success",
    "code": 0,
    "data": {
        "heroId": "104",
        "hero": "LANCELOT",
        "url_name": "Lancelot",
        "languageList": '["en","id"]',
        "info": json.dumps({"background_land": IMG, "share_port": IMG}),
        "pageData": json.dumps({
            "hero": {
                "title": "Blade of Roses",
                "name": "Lancelot",
                "voiceText": "Thorns remain should petals fall.",
                "audio": "//audio.test/voice.mp3?v=1",
                "desc": "In the west ...",
                "content": [{"type": "text", "content": " In the west ... "}, {"type": "img", "content": IMG}],
            },
            "stories": {"data": []},
            "slide": {"title": ["One", "Two"], "desc": ["First text", "Second text"], "data": [[{"type": "text", "content": "First text"}]]},
            "role": {"type": "Assassin", "img": IMG, "link": "https://profiles.test/hero/47"},
            "area": [],
            "relate": {"data": [{"img": IMG, "link": "Odette", "url_name": "Odette", "relation": "lover", "is_online": 1}]},
        }),
    },
}
REGION = {
    "code": 0,
    "data": {
        "areaId": "32",
        "area": "Eruditio",
        "url_name": "Eruditio",
        "pageData": json.dumps({
            "home": {"plate_name": "Eruditio", "img": IMG, "area_name_pic": IMG, "title": "Intro", "content": [{"type": "text", "content": "Intro"}]},
            "heros": {"title": "Heroes in Eruditio", "data": [{"img": IMG, "link": "Natan", "url_name": "Natan"}]},
        }),
        "storyContent": json.dumps({"area_module": [{
            "title": "History", "icon": IMG, "img": [IMG, IMG], "big_image": [IMG], "subtitle": [None, "Later"],
            "desc": ["Page one", "Page two"], "data": [[{"type": "text", "content": "Page one"}], []],
        }]}),
        "info": "{}",
    },
}
ALBUM = {
    "code": 0,
    "data": {
        "id": "110", "type": "2", "title": "The Green Innocence", "hero_name": "Floryn", "thumb": IMG,
        "video_desc": "A seed.", "video_link": "https://www.youtube.com/embed/abc",
        "relation_hero": [{"img": IMG, "name": "Floryn", "nickname": "The Budding Hope", "id": "119", "url_name": "Floryn"}],
        "relation_content": [], "next_album_id": "43", "comic_content": [IMG],
    },
}
PRAISE = {"code": 0, "message": "success", "data": {"count": 917, "is_praise": 0}}
LIST = {"code": 0, "data": []}
CONFIG = {
    "code": 0,
    "data": {
        "special_album_id": "77",
        "hero_banner": [{"pic_url": IMG, "link_url": "Necrokeep", "route_url": "NecroKeep"}],
        "hero_ac_001": {"share": [{"share_title": "", "share_desc": "Share", "share_img": IMG}], "data": [
            {"name": "Yin", "desc": "Martial Genius", "story_title": "Roots", "story_content": "Story", "comics_id": "137", "comics_img": IMG, "cg_link": "https://www.youtube.com/embed/x", "cg_img": IMG},
        ]},
        "necroKeep_ac_002": {
            "share": [{"share_title": "NECROKEEP", "pop_text": "Mist"}], "end_time": "2022-07-09 00:00:00", "music": "//audio.test/m.mp3",
            "archive": [{"name": "Vexana", "story_name": "UNDYING HOPE", "story": [{"show_type": "text", "text": "Once", "img": ""}, {"show_type": "img", "text": "", "img": IMG, "img_big": IMG}]}],
            "book": {"scene": [{"name": "Necrokeep", "introduction": "Fort", "imgData": [{"img": IMG, "img_big": IMG}]}], "creatures": [], "song_name": "Song", "song": "Lyrics"},
            "video": {"comic": [{"name": "ANNE", "poster": IMG, "comic_id": "182"}], "cg": []},
        },
    },
}
METAVERSE = {
    "code": 0,
    "data": {
        "share": [{"share_title": "Sephirah Universe", "share_desc": "Defend", "share_img": IMG}],
        "world_outlook": "A world.",
        "super_hero": [{"id": "1", "name": "Lancelot", "desc": "hero1 desc", "hero_img": IMG, "video_url": "", "cartoon": [{"cover_picture": IMG}]}],
        "super_villain": [{"id": "8", "name": "Moskov", "desc": "villain3 desc", "title": "The Outcast", "blog": "Bio"}],
        "original_painting": [{"id": "8", "img": IMG}],
        "doujin_comic": [{"id": "8", "img": IMG, "author": "@someone"}],
        "cartoon": [{"title": "The Fallen", "cover_picture": IMG, "url": "185"}],
    },
}


class LoreSite:
    """Stand-in for the lore site: records every call and answers by path."""

    def __init__(self) -> None:
        self.answers: dict[str, Any] = {
            "/getData": STORY, "/album/detail": ALBUM, "/praise/getPraise": PRAISE, "/index/config": CONFIG,
            "/superHero/base": METAVERSE, "/hero/getHeroList": LIST, "/index/list": LIST, "/album/list": LIST,
            "/area/list": LIST, "/index/bannerList": LIST,
        }
        self.calls: list[dict[str, Any]] = []

    def _answer(self, url: str, call: dict[str, Any]) -> Any:
        path = url.removeprefix(UpstreamProvider.get(lore.BASE_TOKEN))
        self.calls.append({"path": path, **call})
        return copy.deepcopy(self.answers[path])

    def form(self, *, url: str, method: str, headers: dict[str, str], payload: dict[str, Any]) -> Any:
        return self._answer(url, {"method": method, "form": payload, "headers": headers})

    def json(self, *, method: str, url: str, headers: dict[str, str], params: dict[str, Any] | None = None, payload: Any = None) -> Any:
        return self._answer(url, {"method": method, "form": params, "headers": headers})


@pytest.fixture
def site(monkeypatch) -> LoreSite:
    fake = LoreSite()
    monkeypatch.setattr("app.services.lore.request_form", fake.form)
    monkeypatch.setattr("app.services.lore.request_json", fake.json)
    return fake


def test_every_post_carries_an_empty_token_and_the_lore_sites_own_language_code(site: LoreSite) -> None:
    assert client.get("/api/lore/heroes/Lancelot", params={"lang": "ms"}).status_code == 200
    assert client.get("/api/lore/collections/110", params={"lang": "pt"}).status_code == 200

    story, album, likes = site.calls
    assert story["path"] == "/getData" and story["method"] == "POST"
    assert story["form"] == {"name": "Lancelot", "type": "story", "lang": "my", "is_preview": 0, "sort": "", "token": ""}
    assert album["form"] == {"id": 110, "lang": "pt_BR", "token": ""}
    assert likes["form"] == {"id": 110, "type": 3, "token": ""}
    assert story["headers"]["Origin"] == "https://play.mobilelegends.com"


@pytest.mark.parametrize("lang", ["de", "my", "pt_BR", "ja"])
def test_only_the_five_languages_of_the_lore_site_are_accepted(site: LoreSite, lang: str) -> None:
    assert client.get("/api/lore/heroes/Miya", params={"lang": lang}).status_code == 422
    assert site.calls == []


def test_a_hero_story_is_decoded_into_blocks_chapters_and_relations(site: LoreSite) -> None:
    response = client.get("/api/lore/heroes/Lancelot")

    assert response.status_code == 200
    assert response.headers["cache-control"].startswith("public")
    data = response.json()["data"]
    assert data["hero_id"] == 104 and data["slug"] == "Lancelot" and data["title"] == "Blade of Roses"
    assert data["voice"] == "https://audio.test/voice.mp3"
    assert data["content"] == [{"type": "text", "text": "In the west ..."}, {"type": "image", "image": IMG_URL}]
    assert data["chapters"] == [
        {"title": "One", "content": [{"type": "text", "text": "First text"}]},
        {"title": "Two", "content": [{"type": "text", "text": "Second text"}]},
    ]
    assert data["role"] == {"name": "Assassin", "image": IMG_URL}
    assert data["relations"] == [{"slug": "Odette", "relation": "lover", "image": IMG_URL, "available": True, "detail": "/api/lore/heroes/Odette"}]
    assert data["images"]["background_landscape"] == IMG_URL
    assert data["url"] == "https://play.mobilelegends.com/lore/hero/Lancelot"


def test_images_get_https_lose_the_sizing_query_and_go_through_the_proxy() -> None:
    assert lore.image(IMG) == IMG_URL
    assert lore.image("") is None and lore.image(None) is None
    proxied = wsrv_url("https://images.test/a.jpg")
    assert lore.image(proxied) == proxied
    assert lore.media("//audio.test/a.mp3?x=1") == "https://audio.test/a.mp3"


def test_editor_html_in_a_text_becomes_plain_text_with_its_pictures_as_image_blocks() -> None:
    # As in Novaria's story (Dec 2026): italics with inline styles, an <img> inside a paragraph, entities.
    raw = (
        'She woke up.\n \n<i style="font-style: italic;">The star</i> shone &amp; faded.'
        f'<img src="{IMG}">After&nbsp;that<br/>she knew.<p>One</p><p>Two</p><script>x()</script>'
    )
    assert lore.content_blocks([{"type": "text", "content": raw}]) == [
        {"type": "text", "text": "She woke up.\n\nThe star shone & faded."},
        {"type": "image", "image": IMG_URL},
        {"type": "text", "text": "After that\nshe knew.One\nTwo"},
    ]
    assert lore.plain_text("<b>Blade</b> of Roses") == "Blade of Roses"
    assert lore.plain_text("2 < 3 and 3 > 2") == "2 < 3 and 3 > 2"
    assert lore.plain_text("<i></i>") is None
    assert lore.text_blocks("<img src=\"\"><img alt=x>") == []
    # The editor's backwards break and extra slashes (Forsaken Light, collection 228).
    assert lore.plain_text("One</br>Two") == "One\nTwo"
    assert lore.text_blocks('<img src="//////images.test/web/admin/image/abc.jpg?w=1">') == [{"type": "image", "image": IMG_URL}]


def test_no_answer_carries_html(site: LoreSite) -> None:
    site.answers["/getData"] = _with_html(copy.deepcopy(STORY))
    data = client.get("/api/lore/heroes/Lancelot").json()["data"]
    text = json.dumps(data)
    assert "<i" not in text and "<img" not in text and "<b>" not in text and "&amp;" not in text and "<p>" not in text
    assert data["title"] == "Blade of Roses"
    assert data["content"] == [{"type": "text", "text": "Thorns & roses"}, {"type": "image", "image": IMG_URL}]
    assert data["chapters"][0]["content"] == [{"type": "text", "text": "First text"}]


def _with_html(story: dict[str, Any]) -> dict[str, Any]:
    page = json.loads(story["data"]["pageData"])
    page["hero"]["content"] = [{"type": "text", "content": f'<i style="x">Thorns</i> &amp; roses<img src="{IMG}">'}]
    page["hero"]["title"] = "Blade <b>of</b> Roses"
    page["slide"]["desc"] = ["<p>First&nbsp;text</p>", "Second text"]
    page["slide"]["data"] = []
    story["data"]["pageData"] = json.dumps(page)
    return story


def test_a_missing_hero_is_a_private_404(site: LoreSite) -> None:
    site.answers["/getData"] = {"status": "error", "code": 404, "message": "not found"}

    response = client.get("/api/lore/heroes/Nobody")

    assert response.status_code == 404
    assert response.json()["code"] == "LORE_NOT_FOUND"
    assert response.headers["cache-control"] == "private"


def test_a_missing_collection_answers_an_empty_list_upstream_and_404_here(site: LoreSite) -> None:
    site.answers["/album/detail"] = {"status": "success", "code": 0, "data": []}

    response = client.get("/api/lore/collections/999999")

    assert response.status_code == 404
    assert response.json()["code"] == "LORE_NOT_FOUND"


def test_another_upstream_error_is_a_503_never_a_500(site: LoreSite) -> None:
    site.answers["/superHero/base"] = {"code": 500, "msg": "busy"}

    response = client.get("/api/lore/metaverse")

    assert response.status_code == 503
    assert response.json()["code"] == "UPSTREAM_UNAVAILABLE"


def test_the_hero_list_counts_pages_from_one_and_the_lore_site_from_zero(site: LoreSite) -> None:
    site.answers["/hero/getHeroList"] = {"code": 0, "data": [
        {"id": 193, "url_name": "Hirara", "title": "Fallen Scarlet", "hero_cast_image": IMG, "name": "Hirara\n\n\n"},
    ]}

    data = client.get("/api/lore/heroes", params={"index": 2}).json()["data"]

    assert site.calls[0]["form"] == {"page": 1, "index_page": 15, "lang": "en", "token": ""}
    assert data["index"] == 2 and data["size"] == 15 and data["count"] == 1 and data["has_more"] is False
    assert data["records"] == [{"id": 193, "slug": "Hirara", "name": "Hirara", "title": "Fallen Scarlet", "image": IMG_URL, "detail": "/api/lore/heroes/Hirara"}]


@pytest.mark.parametrize(
    ("tab", "sort", "type_", "sort_"),
    [("all", "newest", 0, 1), ("side-story", "oldest", 1, 2), ("teaser", "hottest", 2, 3), ("comic", "newest", 3, 1)],
)
def test_collection_tabs_and_sorts_map_to_the_lore_sites_numbers(site: LoreSite, tab: str, sort: str, type_: int, sort_: int) -> None:
    assert client.get("/api/lore/collections", params={"tab": tab, "sort": sort, "size": 5, "index": 3}).status_code == 200
    assert site.calls[0]["form"] == {"type": type_, "sort": sort_, "page": 3, "page_size": 5, "lang": "en", "token": ""}


def test_page_sizes_above_100_are_refused(site: LoreSite) -> None:
    assert client.get("/api/lore/collections", params={"size": 101}).status_code == 422
    assert client.get("/api/lore/regions", params={"size": 0}).status_code == 422


def test_the_feed_drops_repeated_cards_and_pages_until_an_empty_page(site: LoreSite) -> None:
    card = {"id": 98, "type_id": 3, "business_type_id": 3, "url_name": "98", "name": 3, "desc": "Visitors", "thumb": IMG}
    hero = {"id": 172, "type_id": 1, "business_type_id": 0, "url_name": "Moskov", "name": "Moskov\n", "desc": "Spear", "thumb": IMG}
    site.answers["/index/list"] = {"code": 0, "data": [card, card, hero]}

    data = client.get("/api/lore/feed", params={"tab": "hottest", "size": 10}).json()["data"]

    assert site.calls[0]["form"]["type"] == 2
    assert data["count"] == 2 and data["has_more"] is True
    comic, moskov = data["records"]
    assert comic["kind"] == "collection" and comic["collection_type"] == "comic" and comic["detail"] == "/api/lore/collections/98"
    assert moskov["kind"] == "hero" and moskov["name"] == "Moskov" and moskov["detail"] == "/api/lore/heroes/Moskov"

    site.answers["/index/list"] = LIST
    assert client.get("/api/lore/feed", params={"index": 9}).json()["data"]["has_more"] is False


def test_a_region_has_its_heroes_and_sections_as_pages(site: LoreSite) -> None:
    site.answers["/getData"] = REGION

    data = client.get("/api/lore/regions/Eruditio").json()["data"]

    assert site.calls[0]["form"]["type"] == "area"
    assert data["id"] == 32 and data["name"] == "Eruditio"
    assert data["heroes"] == [{"slug": "Natan", "image": IMG_URL, "detail": "/api/lore/heroes/Natan"}]
    (section,) = data["sections"]
    assert section["title"] == "History"
    assert section["pages"] == [
        {"subtitle": None, "image": IMG_URL, "image_large": IMG_URL, "content": [{"type": "text", "text": "Page one"}]},
        {"subtitle": "Later", "image": IMG_URL, "image_large": None, "content": [{"type": "text", "text": "Page two"}]},
    ]


def test_a_collection_has_its_video_pages_heroes_and_likes(site: LoreSite) -> None:
    data = client.get("/api/lore/collections/110").json()["data"]

    assert data["type"] == "teaser"
    assert data["video"] == {"description": "A seed.", "url": "https://www.youtube.com/embed/abc"}
    assert data["pages"] == [IMG_URL]
    assert data["heroes"][0]["slug"] == "Floryn" and data["heroes"][0]["detail"] == "/api/lore/heroes/Floryn"
    assert data["next"] == {"id": 43, "detail": "/api/lore/collections/43"}
    assert data["likes"] == 917
    assert data["url"] == "https://play.mobilelegends.com/lore/albumitem/110/2/en"


def test_the_metaverse_leaves_out_the_placeholder_descriptions(site: LoreSite) -> None:
    data = client.get("/api/lore/metaverse").json()["data"]

    assert site.calls[0]["method"] == "GET" and site.calls[0]["form"] == {"lang": "en"}
    assert "hero1 desc" not in json.dumps(data) and "villain3 desc" not in json.dumps(data)
    assert data["villains"][0]["biography"] == "Bio" and data["heroes"][0]["video"] is None
    assert data["animations"] == [{"title": "The Fallen", "image": IMG_URL, "collection_id": 185, "detail": "/api/lore/collections/185"}]


def test_home_links_the_featured_event_pages(site: LoreSite) -> None:
    data = client.get("/api/lore/home").json()["data"]

    assert data["featured"] == [{"title": "Necrokeep", "image": IMG_URL, "event": "necrokeep", "detail": "/api/lore/events/necrokeep"}]
    assert data["special_collection"] == {"id": 77, "detail": "/api/lore/collections/77"}


def test_event_pages_come_from_the_home_settings(site: LoreSite) -> None:
    light = client.get("/api/lore/events/forsaken-light").json()["data"]
    keep = client.get("/api/lore/events/necrokeep").json()["data"]

    assert light["heroes"][0]["comic"] == {"collection_id": 137, "image": IMG_URL, "detail": "/api/lore/collections/137"}
    assert keep["characters"][0]["story"]["content"] == [
        {"type": "text", "text": "Once"},
        {"type": "image", "image": IMG_URL, "image_large": IMG_URL},
    ]
    assert keep["music"] == "https://audio.test/m.mp3" and keep["share"]["popup"] == "Mist"
    assert client.get("/api/lore/events/somewhere").status_code == 422


def test_the_hero_shortcut_finds_the_slug_in_the_hero_data(site: LoreSite, monkeypatch) -> None:
    from app.api.routers import heroes

    monkeypatch.setattr(heroes, "require_hero_id", lambda identifier, lang: 104)
    detail = {"code": 0, "data": {"records": [{"data": {"url": "https://play.mobilelegends.com/lore/hero/Lancelot"}}]}}
    monkeypatch.setattr(heroes, "fetch_hero_post", lambda source, payload, lang: detail)

    response = client.get("/api/heroes/lancelot/lore", params={"lang": "id"})

    assert response.status_code == 200
    assert site.calls[0]["form"]["name"] == "Lancelot" and site.calls[0]["form"]["lang"] == "id"
    assert response.json()["data"]["slug"] == "Lancelot"

    monkeypatch.setattr(heroes, "fetch_hero_post", lambda source, payload, lang: {"code": 0, "data": {"records": [{"data": {}}]}})
    assert client.get("/api/heroes/lancelot/lore").status_code == 404


def test_the_voice_line_comes_from_the_lore_page(monkeypatch) -> None:
    from app.api.routers import heroes

    monkeypatch.setattr(heroes, "require_hero_id", lambda identifier, lang: 17)
    story = {
        "code": 0,
        "data": {
            "name": "FANNY",
            "title": "BLADE DANCER",
            "quote": "Sir, what's your command?",
            "voice": "https://audio.test/voice/fanny.mp3",
            "url": "https://lore.test/hero/Fanny",
        },
    }
    monkeypatch.setattr(heroes, "hero_lore", lambda identifier, lang: story)

    data = client.get("/api/heroes/fanny/voice").json()["data"]

    assert data == {
        "hero_id": 17,
        "name": "Fanny",
        "title": "Blade Dancer",
        "quote": "Sir, what's your command?",
        "audio": "https://audio.test/voice/fanny.mp3",
        "audio_format": "mp3",
        "lore": "/api/heroes/17/lore",
        "url": "https://lore.test/hero/Fanny",
    }

    monkeypatch.setattr(heroes, "hero_lore", lambda identifier, lang: {"code": 0, "data": {**story["data"], "voice": ""}})
    silent = client.get("/api/heroes/fanny/voice").json()["data"]
    assert silent["audio"] is None and silent["audio_format"] is None
