"""Keep the content source's own bookkeeping out of every answer.

The hero, academy, news and media answers come from one content source, and each record carries fields that only
mean something inside it: the ids of its objects, forms and channels (the same numbers `UpstreamProvider` keeps as
encrypted tokens), link and source ids, the staff accounts that edited a record, internal captions, and the author
key of a player's build. ``public_json`` drops them once, when an answer is fetched (`services/source.post_source`), so
the cached copy every caller shares is already clean, and the OpenAPI examples go through the same function.

A list of channels keeps only our own name for each channel (``key``: the value the endpoints take, such as
``patch`` or ``skins``) and its title.
"""
from __future__ import annotations

from functools import cache
from typing import Any

# Fields the source adds to its records. Content fields never use these names.
INTERNAL_FIELDS = frozenset(
    {
        "_object",
        "_id",
        "_createdAt",
        "_updatedAt",
        "sourceId",
        "linkId",
        "form",
        "formId",
        "configId",
        "createdUser",
        "updatedUser",
        "caption",
        "uin",
    }
)

# Our name for each channel token (`core/security.py`).
_CHANNEL_KEYS = {
    "news_channel_for_you": "for-you",
    "news_channel_patch": "patch",
    "news_channel_events": "events",
    "news_channel_esports": "esports",
    "news_channel_bulletin": "bulletin",
    "video_channel_for_you": "for-you",
    "video_channel_hot": "hot",
    "video_channel_heroes": "heroes",
    "video_channel_patch": "patch",
    "video_channel_skins": "skins",
    "fan_art_channel_new": "new",
    "fan_art_channel_illustration": "illustration",
    "fan_art_channel_design": "design",
    "fan_art_channel_comics": "comics",
    "fan_art_channel_fun_corner": "fun-corner",
    "hero_wallpaper_channel": "wallpapers",
}


@cache
def _channel_keys() -> dict[int, str]:
    """Channel id -> our name, decrypted on first use (never at import: the Worker snapshots module state)."""
    from app.core.security import UpstreamProvider

    keys: dict[int, str] = {}
    for token, key in _CHANNEL_KEYS.items():
        try:
            keys[UpstreamProvider.get_int(token)] = key
        except Exception:  # noqa: BLE001 - a token that cannot be read (no ADDRESS_KEY in a test) has no name
            continue
    return keys


def channel_key(channel: Any) -> str | None:
    """Our name for a channel the source lists, or its parent's (a sub-channel), else None."""
    if not isinstance(channel, dict):
        return None
    keys = _channel_keys()
    for candidate in (channel.get("id"), (channel.get("parent") or {}).get("id") if isinstance(channel.get("parent"), dict) else None):
        if isinstance(candidate, int) and candidate in keys:
            return keys[candidate]
    return None


def _public_channel(channel: Any) -> Any:
    if not isinstance(channel, dict) or "key" in channel and "id" not in channel:
        return channel
    return {"key": channel_key(channel), "title": channel.get("title")}


def public_json(data: Any, *, channels: bool = True) -> Any:
    """A copy of ``data`` without the source's internal fields, with channels named our way (unless ``channels`` is
    False: naming them decrypts the channel tokens, which loads cryptography)."""
    if isinstance(data, list):
        return [public_json(item, channels=channels) for item in data]
    if isinstance(data, dict):
        cleaned: dict[str, Any] = {}
        for key, value in data.items():
            if key in INTERNAL_FIELDS:
                continue
            if channels and key == "channel" and isinstance(value, list):
                cleaned[key] = [_public_channel(item) for item in value]
            else:
                cleaned[key] = public_json(value, channels=channels)
        return cleaned
    return data


def public_examples(schema: Any) -> Any:
    """Drop the internal fields from every ``example``/``examples`` value of an OpenAPI schema, leaving the schema
    itself alone. Examples write channels as ``{key, title}`` already: the schema is built in `warm()`, inside the
    Worker's startup snapshot, where decrypting the channel tokens would load cryptography (0.8 MB)."""
    if isinstance(schema, list):
        return [public_examples(item) for item in schema]
    if isinstance(schema, dict):
        return {
            key: public_json(value, channels=False) if key in ("example", "examples") else public_examples(value)
            for key, value in schema.items()
        }
    return schema
