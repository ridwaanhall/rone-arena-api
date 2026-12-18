"""End-to-end checks against the real upstream game-data service.

These call every public endpoint and assert on the data that comes back, not
just the status code, so they catch upstream schema or source-ID drift.
They need network access and valid upstream keys, so they only run on demand:

    LIVE_UPSTREAM=1 pytest tests/test_live_upstream.py
"""
from __future__ import annotations

import os
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.main import app  # noqa: E402

pytestmark = pytest.mark.skipif(not os.getenv("LIVE_UPSTREAM"), reason="set LIVE_UPSTREAM=1 to hit the real upstream")

client = TestClient(app)
MIYA = 1


def records(path: str, **params: Any) -> list[dict[str, Any]]:
    """GET an upstream-backed endpoint and return its record payloads."""
    response = client.get(path, params=params)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["code"] == 0, body
    found = body["data"]["records"]
    assert found, f"{path} returned no records"
    return [record["data"] for record in found]


def total(path: str, **params: Any) -> int:
    return client.get(path, params=params).json()["data"]["total"]


# ---------------------------------------------------------------- heroes


def test_hero_list_is_sorted_and_named() -> None:
    newest = records("/api/heroes", size=5)
    ids = [hero["hero_id"] for hero in newest]
    assert ids == sorted(ids, reverse=True)
    assert all(hero["hero"]["data"]["name"] for hero in newest)
    assert records("/api/heroes", size=1, order="asc")[0]["hero_id"] == 1
    assert total("/api/heroes") >= 100


def test_hero_rank_sorts_by_requested_field() -> None:
    ranked = records("/api/heroes/rank", sort_field="ban_rate", sort_order="desc", size=10, days="7", rank="mythic")
    rates = [hero["main_hero_ban_rate"] for hero in ranked]
    assert rates == sorted(rates, reverse=True)
    assert all(0 <= hero["main_hero_win_rate"] <= 1 for hero in ranked)


def test_hero_positions_filter_by_role_and_lane() -> None:
    mids = records("/api/heroes/positions", role="mage", lane="mid", size=50)
    for hero in mids:
        # Single-role/lane heroes are padded with "" placeholders upstream.
        roles = {entry["data"]["sort_title"] for entry in hero["hero"]["data"]["sortid"] if entry}
        lanes = {entry["data"]["road_sort_id"] for entry in hero["hero"]["data"]["roadsort"] if entry}
        assert "mage" in roles
        assert "2" in lanes
    assert total("/api/heroes/positions", role="mage", lane="mid") < total("/api/heroes")


def test_hero_detail_by_id_and_by_name_match() -> None:
    by_id = records(f"/api/heroes/{MIYA}")[0]
    by_name = records("/api/heroes/MiYa")[0]
    assert by_id["hero"]["data"]["name"] == "Miya"
    assert by_name["hero"]["data"]["heroid"] == MIYA


@pytest.mark.parametrize(("rank", "code"), [("all", "101"), ("mythic", "7"), ("glory", "9")])
def test_hero_stats_respect_rank(rank: str, code: str) -> None:
    stats = records(f"/api/heroes/{MIYA}/stats", rank=rank)[0]
    assert stats["main_heroid"] == MIYA
    assert stats["bigrank"] == code
    assert stats["match_type"] == "1"


def test_hero_skill_combos() -> None:
    combos = records(f"/api/heroes/{MIYA}/skill-combos")
    assert all(combo["hero_id"] == MIYA and combo["skill_id"] for combo in combos)


@pytest.mark.parametrize(("device", "resolution"), [("desktop", "1920x1080"), ("mobile", "1080x1920")])
def test_hero_wallpapers_match_hero_and_device(device: str, resolution: str) -> None:
    wallpapers = records("/api/heroes/hirara/wallpapers", device=device)
    for wallpaper in wallpapers:
        assert 133 in wallpaper["heroid"]
        assert resolution in {picture["resolution"] for picture in wallpaper["pictures"]}
        assert all(picture["url"].startswith("https://") for picture in wallpaper["pictures"])


@pytest.mark.parametrize("days", ["7", "15", "30"])
def test_hero_trends_cover_requested_window(days: str) -> None:
    trend = records(f"/api/heroes/{MIYA}/trends", **{"past-days": days})[0]
    assert trend["main_heroid"] == MIYA
    assert len(trend["win_rate"]) == int(days)


def test_hero_relations() -> None:
    relation = records(f"/api/heroes/{MIYA}/relations")[0]
    assert relation["hero_id"] == MIYA
    assert set(relation["relation"]) >= {"assist", "strong", "weak"}


@pytest.mark.parametrize(("path", "match_type"), [("counters", "0"), ("compatibility", "1")])
def test_hero_matchups(path: str, match_type: str) -> None:
    matchup = records(f"/api/heroes/{MIYA}/{path}", days="3", rank="legend")[0]
    assert matchup["main_heroid"] == MIYA
    assert matchup["match_type"] == match_type
    assert matchup["bigrank"] == "6"
    assert matchup["sub_hero"]


def test_hero_errors() -> None:
    assert client.get("/api/heroes/99999").status_code == 422
    assert client.get("/api/heroes/definitely-not-a-hero").status_code == 404


def test_localized_hero_list() -> None:
    assert records("/api/heroes", size=1, lang="id")


# ---------------------------------------------------------------- academy


@pytest.mark.parametrize(
    "path",
    [
        "/api/academy/heroes/catalog",
        "/api/academy/roles",
        "/api/academy/equipment",
        "/api/academy/equipment/expanded",
        "/api/academy/spells",
        "/api/academy/emblems",
        "/api/academy/ranks",
    ],
)
def test_academy_reference_lists(path: str) -> None:
    assert records(path, size=3)
    assert total(path) > 0


def test_academy_patch_versions() -> None:
    versions = records("/api/academy/meta/version", size=3)
    assert all(version["game_version"].count(".") == 2 for version in versions)


def test_academy_rank_lookup_contains_rank_id() -> None:
    rank = records("/api/academy/ranks/5")[0]
    assert rank["rankid_start"] <= 5 <= rank["rankid_end"]


def test_academy_recommended_list_and_detail() -> None:
    response = client.get("/api/academy/recommended", params={"size": 1})
    post = response.json()["data"]["records"][0]
    detail = client.get(f"/api/academy/recommended/{post['id']}").json()
    assert detail["data"]["records"][0]["id"] == post["id"]


def test_academy_heroes_filter_by_role() -> None:
    assert total("/api/academy/heroes", role="tank") < total("/api/academy/heroes/catalog")


def test_academy_hero_stats_and_trends() -> None:
    assert records(f"/api/academy/heroes/{MIYA}/stats")[0]["main_heroid"] == MIYA
    trend = records(f"/api/academy/heroes/{MIYA}/trends", days="15")[0]
    assert len(trend["win_rate"]) == 15


def test_academy_hero_lane() -> None:
    lane = records(f"/api/academy/heroes/{MIYA}/lane")[0]
    assert lane["hero_id"] == MIYA
    assert lane["hero"]["data"]["roadsort"]


@pytest.mark.parametrize("path", ["win-rate/timeline", "builds"])
def test_academy_lane_scoped_data(path: str) -> None:
    data = records(f"/api/academy/heroes/{MIYA}/{path}", lane="gold", rank="mythic")[0]
    assert data["heroid"] == MIYA
    assert data["real_road"] == 5
    assert data["big_rank"] == "7"


@pytest.mark.parametrize(("path", "camp_type"), [("counters", "0"), ("teammates", "1")])
def test_academy_matchups(path: str, camp_type: str) -> None:
    matchup = records(f"/api/academy/heroes/{MIYA}/{path}")[0]
    assert matchup["main_heroid"] == MIYA
    assert matchup["camp_type"] == camp_type


def test_academy_hero_recommended_posts_are_for_that_hero() -> None:
    response = client.get(f"/api/academy/heroes/{MIYA}/recommended", params={"size": 3})
    posts = response.json()["data"]["records"]
    assert posts
    assert all(post["data"]["data"]["hero"]["hero_id"] == MIYA for post in posts)


# ---------------------------------------------------------------- addon


def test_win_rate_calculator() -> None:
    body = client.get("/api/addon/win-rate-calculator", params={"match-now": 100, "wr-now": 50, "wr-future": 75}).json()
    assert body["required_no_lose_matches"] == 100


def test_ip_lookup() -> None:
    body = client.get("/api/addon/ip").json()
    assert body["code"] == 0
    assert {"city", "country"} <= set(body["data"])


@pytest.mark.parametrize(("device", "resolution"), [("desktop", "1920x1080"), ("mobile", "1080x1920")])
def test_wallpaper_gallery_pages_through_every_hero(device: str, resolution: str) -> None:
    first = records("/api/heroes/wallpapers", device=device, size=5)
    second = records("/api/heroes/wallpapers", device=device, size=5, index=2)
    assert first and second
    urls = lambda page: {picture["url"] for wallpaper in page for picture in wallpaper["pictures"]}
    assert urls(first).isdisjoint(urls(second))
    for wallpaper in first + second:
        assert resolution in {picture["resolution"] for picture in wallpaper["pictures"]}


# ---- esports (calls are sequential: the league sites sit behind a firewall too)


def first_played(schedule: dict[str, Any]) -> dict[str, Any]:
    matches = [m for week in schedule["weeks"] for day in week["days"] for m in day["matches"]]
    return next(m for m in matches if m["match_id"] and m["score1"] is not None)


def test_esports_id_schedule_standings_and_match() -> None:
    schedule = client.get("/api/esports/id/schedule").json()
    assert schedule["weeks"][0]["week"] == 1 and len(schedule["weeks"]) >= 8
    assert client.get("/api/esports/id/schedule", params={"week": 1}).json()["weeks"][0]["days"]
    in_indonesian = client.get("/api/esports/id/schedule", params={"week": 1, "lang": "id"}).json()
    assert in_indonesian["weeks"][0]["days"][0]["label"] != schedule["weeks"][0]["days"][0]["label"]

    standings = client.get("/api/esports/id/standings").json()["standings"]
    assert standings[0]["rank"] == 1 and standings[0]["team"]["logo"]

    match = client.get(f"/api/esports/id/matches/{first_played(schedule)['match_id']}")
    assert match.status_code == 200, match.text
    for game_team in match.json()["games"][0]["teams"]:
        assert len(game_team["players"]) == 5
        assert all(p["damage_dealt"] and p["gold"] and p["items"] for p in game_team["players"])

    playoffs = client.get("/api/esports/id/playoffs").json()
    assert playoffs["days"] and playoffs["seeds"] and playoffs["bracket_image"].startswith("https://wsrv.nl/")
    assert all(m["round"] for day in playoffs["days"] for m in day["matches"])


def test_esports_ph_schedule_standings_and_match() -> None:
    schedule = client.get("/api/esports/ph/schedule").json()
    assert len(schedule["weeks"]) >= 1

    standings = client.get("/api/esports/ph/standings").json()["standings"]
    assert standings[0]["rank"] == 1 and standings[0]["team"]["logo"]

    match = client.get(f"/api/esports/ph/matches/{first_played(schedule)['match_id']}")
    assert match.status_code == 200, match.text
    game = match.json()["games"][0]
    assert game["timeline_minutes"]
    for game_team in game["teams"]:
        assert len(game_team["players"]) == 5
        assert all(p["item_sequence"] and p["damage_dealt"] is not None for p in game_team["players"])
    assert game["duration_estimate_seconds"] and 300 < game["duration_estimate_seconds"] < 3600

    playoffs = client.get("/api/esports/ph/playoffs").json()
    assert playoffs["days"] and playoffs["seeds"] and playoffs["bracket_image"].startswith("https://wsrv.nl/")


# ---------------------------------------------------------------- news


@pytest.mark.parametrize("channel", ["for-you", "patch", "events", "esports", "bulletin"])
def test_news_channels_list_titled_posts(channel: str) -> None:
    posts = records("/api/news", channel=channel, size=5)
    assert all(post["title"] and post["kind"] in {"article", "video"} and post["start_time"] for post in posts)


def test_news_search_sort_and_article() -> None:
    found = records("/api/news", search="patch notes", channel="patch", size=3)
    assert all("patch notes" in post["title"].lower() for post in found)

    popular = client.get("/api/news", params={"sort": "popular", "size": 5}).json()["data"]["records"]
    views = [post["dynamic"]["views"] for post in popular]
    assert views == sorted(views, reverse=True)

    newest = client.get("/api/news", params={"channel": "patch", "size": 1}).json()["data"]["records"][0]
    article = records(f"/api/news/{newest['id']}")[0]
    assert article["title"] == newest["data"]["title"] and article["body"] and article["author"]["name"]

    assert client.get("/api/news/999999999").status_code == 404


# ---------------------------------------------------------------- media


@pytest.mark.parametrize("channel", ["for-you", "hot", "heroes", "patch", "skins"])
def test_video_channels_list_titled_videos(channel: str) -> None:
    videos = records("/api/media/videos", channel=channel, size=5)
    assert all(video["title"] and video["kind"] == "video" and video["cover"] for video in videos)


def test_videos_by_hero_and_a_video() -> None:
    newest = client.get("/api/media/videos", params={"channel": "heroes", "size": 1}).json()["data"]["records"][0]
    video = records(f"/api/media/videos/{newest['id']}")[0]
    assert video["title"] == newest["data"]["title"] and video["video"]
    hero_id = video["hero"][0]["hero_id"]
    assert any(v["id"] == newest["id"] for v in client.get("/api/media/videos", params={"hero": hero_id, "size": 20}).json()["data"]["records"])
    assert client.get("/api/media/videos/999999999").status_code == 404


@pytest.mark.parametrize("channel", ["new", "illustration", "design", "comics", "fun-corner"])
def test_fan_art_channels_list_pictures(channel: str) -> None:
    posts = records("/api/media/fan-art", channel=channel, size=5)
    assert all(post["title"] and post["images"] and "body" not in post for post in posts)
    assert all(image["url"].startswith("https://wsrv.nl/") for post in posts for image in post["images"])


def test_banners_open_posts_the_api_answers() -> None:
    banners = records("/api/media/banners")
    assert all(banner["picture"] and banner["url"] for banner in banners)
    for banner in banners:
        if banner["target"]:
            assert client.get(banner["target"]["path"]).status_code == 200


# ---------------------------------------------------------------- lore
def lore(path: str, **params: Any) -> Any:
    response = client.get(path, params=params)
    assert response.status_code == 200, response.text
    return response.json()["data"]


def test_lore_lists_lead_to_their_details() -> None:
    heroes = lore("/api/lore/heroes")
    assert heroes["count"] == 15 and heroes["has_more"]
    story = lore(heroes["records"][0]["detail"])
    assert story["hero_id"] and story["content"] and story["content"][0]["text"]

    region = lore("/api/lore/regions")["records"][0]
    assert lore(region["detail"])["sections"]

    for tab in ("teaser", "side-story", "comic"):
        item = lore("/api/lore/collections", tab=tab, size=1)["records"][0]
        assert item["type"] == tab
        detail = lore(item["detail"])
        assert detail["video"] or detail["content"] or detail["pages"]

    feed = lore("/api/lore/feed", size=5)
    assert feed["records"] and all(item["detail"] for item in feed["records"])


def test_lore_home_metaverse_events_and_languages() -> None:
    home = lore("/api/lore/home")
    assert home["banners"] and home["featured"]
    assert lore("/api/lore/metaverse")["heroes"]
    assert lore("/api/lore/events/forsaken-light")["heroes"]
    assert lore("/api/lore/events/necrokeep")["characters"]

    english = lore("/api/lore/heroes/Miya")["content"][0]["text"]
    assert lore("/api/lore/heroes/Miya", lang="ms")["content"][0]["text"] != english
    assert lore(f"/api/heroes/{MIYA}/lore")["slug"] == "Miya"
    assert client.get("/api/lore/heroes/NoSuchHeroHere").status_code == 404
