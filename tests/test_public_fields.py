from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core import public_fields
from app.core.public_fields import INTERNAL_FIELDS, public_examples, public_json
from app.main import app
from app.services.media import official_link

client = TestClient(app)


@pytest.fixture
def channel_names(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(public_fields, "_channel_keys", lambda: {111: "patch", 222: "skins"})


def test_internal_fields_are_dropped_at_every_depth() -> None:
    record = {
        "_id": "abc",
        "_createdAt": 1,
        "_updatedAt": 2,
        "sourceId": 3,
        "linkId": [4],
        "form": {"id": 5},
        "uin": "author",
        "id": 7,
        "data": {
            "_object": 6,
            "caption": "staff caption",
            "configId": 8,
            "createdUser": "staff",
            "updatedUser": "staff",
            "name": "Fanny",
            "hero": {"_object": 9, "id": 10, "data": {"name": "Fanny"}},
        },
    }
    assert public_json({"data": {"records": [record]}}) == {
        "data": {"records": [{"id": 7, "data": {"name": "Fanny", "hero": {"id": 10, "data": {"name": "Fanny"}}}}]}
    }


def test_public_json_never_edits_its_input() -> None:
    answer = {"data": {"_object": 1, "name": "x"}}
    public_json(answer)
    assert answer == {"data": {"_object": 1, "name": "x"}}


def test_channels_keep_only_our_name_and_title(channel_names: None) -> None:
    channels = [
        {"_object": 1, "id": 111, "sort": 3, "title": "Patch Notes"},
        {"_object": 1, "id": 999, "parent": {"_object": 1, "id": 222, "title": "Skins"}, "title": "Epic"},
        {"_object": 1, "id": 333, "title": "Somewhere else"},
    ]
    assert public_json({"channel": channels}) == {
        "channel": [
            {"key": "patch", "title": "Patch Notes"},
            {"key": "skins", "title": "Epic"},
            {"key": None, "title": "Somewhere else"},
        ]
    }


def test_channel_names_cover_every_channel_the_endpoints_take() -> None:
    from app.core.enums import FanArtChannelEnum, NewsChannelEnum, VideoChannelEnum

    names = set(public_fields._CHANNEL_KEYS.values())
    for enum in (NewsChannelEnum, VideoChannelEnum, FanArtChannelEnum):
        assert {member.value for member in enum} <= names


def test_examples_are_cleaned_but_schema_properties_are_kept() -> None:
    schema = {
        "properties": {"form": {"type": "string"}},
        "example": {"_id": "x", "form": {"id": 1}, "name": "kept"},
        "content": {"application/json": {"examples": {"one": {"value": {"sourceId": 1, "id": 2}}}}},
    }
    assert public_examples(schema) == {
        "properties": {"form": {"type": "string"}},
        "example": {"name": "kept"},
        "content": {"application/json": {"examples": {"one": {"value": {"id": 2}}}}},
    }


def _keys(value: Any) -> set[str]:
    if isinstance(value, dict):
        return set(value) | {key for item in value.values() for key in _keys(item)}
    if isinstance(value, list):
        return {key for item in value for key in _keys(item)}
    return set()


def test_openapi_examples_show_no_internal_fields() -> None:
    schema = client.get("/api/openapi.json").json()
    examples: list[Any] = []

    def collect(node: Any) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                (examples.append(value) if key in ("example", "examples") else collect(value))
        elif isinstance(node, list):
            for item in node:
                collect(item)

    collect(schema["paths"])
    assert examples
    assert not _keys(examples) & INTERNAL_FIELDS


def test_banner_links_drop_the_channel_id() -> None:
    url = "https://www.example.test/video/detail?channelid=123&videoid=456"
    assert official_link(url) == "https://www.example.test/video/detail?videoid=456"
    assert official_link("https://www.example.test/news?newsid=1") == "https://www.example.test/news?newsid=1"
    assert official_link(None) is None


def test_examples_never_decrypt_the_channel_tokens(monkeypatch: pytest.MonkeyPatch) -> None:
    """The OpenAPI schema is built inside the Worker's startup snapshot: naming channels there loads cryptography."""
    def refuse() -> dict[int, str]:
        raise AssertionError("examples must not decrypt channel tokens")

    monkeypatch.setattr(public_fields, "_channel_keys", refuse)
    example = {"example": {"channel": [{"key": "wallpapers", "title": "Wallpaper"}], "_id": "x"}}
    assert public_examples(example) == {"example": {"channel": [{"key": "wallpapers", "title": "Wallpaper"}]}}


def test_openapi_example_channels_are_written_our_way() -> None:
    channels: list[Any] = []

    def collect(node: Any) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                if key == "channel" and isinstance(value, list):
                    channels.extend(item for item in value if isinstance(item, dict))
                collect(value)
        elif isinstance(node, list):
            for item in node:
                collect(item)

    collect(client.get("/api/openapi.json").json()["paths"])
    assert channels
    assert all(set(channel) == {"key", "title"} for channel in channels)
