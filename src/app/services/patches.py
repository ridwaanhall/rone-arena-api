"""Patch notes, one game patch at a time, read from the official patch notes articles.

The game's own version list (`/api/academy/meta/version`) holds version numbers only, so the changes come from the
news page's patch notes posts (`services/news.py`, channel ``patch``): every post titled with a version, such as
"2.2.38 PATCH NOTES". Their bodies follow one layout since 2024: a heading per section ("Hero Adjustments",
"Battlefield Adjustments", ...), a line ``[Name] (↑)`` per changed hero or item, the same for each of its parts
(``[Skill 1] (↓)``, ``[Passive] (~)``), then plain lines, a change written ``old >> new``. That layout is read with
patterns only (no DOM parser: CPU budget on the Worker), and anything outside it is kept as a note, so a post written
differently still answers, only less structured.
"""
from __future__ import annotations

import html
import re
from typing import Any

from app.core.enums import NewsChannelEnum, NewsSortEnum
from app.core.exceptions import AppError
from app.services.heroes import get_hero_index, normalize_hero_name
from app.services.news import fetch_news, fetch_news_detail
from app.utils.ttl_cache import ttl_cache

PATCH_LIST_SIZE = 50
CACHE_SECONDS = 600

VERSION = re.compile(r"(?<![\d.])(\d+\.\d+\.\d+)(?![\d.])")
CHANGES = {"↑": "buff", "↓": "nerf", "~": "adjust"}
_ENTRY = re.compile(r"^\[(?P<name>[^\[\]]+)\]\s*(?:\((?P<mark>[↑↓~])\))?\s*$")
# New and revamped heroes are introduced by a short line ending in the hero's name ("Revamped Hero: The Protector -
# Bruno"), and their parts carry no mark.
_SEPARATORS = re.compile(r"\s[-–—]\s|:\s")
_SPECIAL_SECTIONS = (("revamp", "revamp"), ("new hero", "new"))
# Parts of a hero or item: these names never start a new hero.
_PART = re.compile(r"^(passive|skill\s*\d|ultimate|attributes?|basic attack|enhanced|special|talent|skill|unique|price|hero feature)\b", re.I)
_BLOCK_TAGS = re.compile(r"<\s*(/?)\s*(h[1-6]|div|p|li|tr|br|table|ul|ol)\b[^>]*>", re.I)
_HEADING_OPEN = re.compile(r"<\s*h([1-3])\b[^>]*>", re.I)
_HEADING_CLOSE = re.compile(r"<\s*/\s*h[1-3]\s*>", re.I)
_TAG = re.compile(r"<[^>]+>")
_SPACE = re.compile(r"[ \t\u00a0\u200b]+")
_HEADING_MARK = "\x00H\x00"


def patch_version(title: Any) -> str | None:
    match = VERSION.search(title) if isinstance(title, str) else None
    return match.group(1) if match else None


def _not_found(version: str) -> AppError:
    return AppError(
        status_code=404,
        code="PATCH_NOT_FOUND",
        message=f"No patch notes for version {version}. See /api/patches for the versions there are.",
    )


@ttl_cache(CACHE_SECONDS)
def list_patches(lang: str) -> list[dict[str, Any]]:
    """Every patch notes post on the news page's first pages, newest first, one per version."""
    answer = fetch_news(
        NewsChannelEnum.PATCH, search=None, tag=None, sort=NewsSortEnum.LATEST, size=PATCH_LIST_SIZE, index=1, lang=lang
    )
    data = answer.get("data") if isinstance(answer, dict) else None
    records = data.get("records") if isinstance(data, dict) else None
    patches: list[dict[str, Any]] = []
    seen: set[str] = set()
    for record in records if isinstance(records, list) else []:
        record_data = record.get("data") if isinstance(record, dict) else None
        if not isinstance(record_data, dict):
            continue
        version = patch_version(record_data.get("title"))
        if version is None or version in seen:
            continue
        seen.add(version)
        patches.append({
            "version": version,
            "title": (record_data.get("title") or "").strip(),
            "post_id": record.get("id"),
            "date": record_data.get("start_time"),
            "cover": record_data.get("cover"),
            "detail": f"/api/patches/{version}",
            "post": f"/api/news/{record.get('id')}",
        })
    return patches


def fetch_patches(lang: str) -> dict[str, Any]:
    patches = list_patches(lang)
    return {"code": 0, "message": "OK", "data": {"total": len(patches), "records": patches}}


def body_lines(body: str) -> list[tuple[str, bool]]:
    """The post's text, one entry per block, each marked True when it is a section heading."""
    text = _HEADING_OPEN.sub("\n" + _HEADING_MARK, body)
    text = _HEADING_CLOSE.sub("\n", text)
    text = _BLOCK_TAGS.sub("\n", text)
    text = html.unescape(_TAG.sub("", text))
    lines: list[tuple[str, bool]] = []
    for raw in text.split("\n"):
        heading = _HEADING_MARK in raw
        line = _SPACE.sub(" ", raw.replace(_HEADING_MARK, "")).strip()
        if line:
            lines.append((line, heading))
    return lines


def _change(line: str) -> dict[str, Any]:
    """A line ``Stat: old >> new`` split into its parts (``stat`` is None when the line names none)."""
    left, _, after = line.partition(">>")
    stat, colon, before = left.partition(":")
    if not colon:
        stat, before = "", left
    return {"text": line, "stat": stat.strip() or None, "before": before.strip() or None, "after": after.strip() or None}


def _target(entry: dict[str, Any]) -> dict[str, Any]:
    """Where the next plain line goes: the last part of an entry, or the entry itself."""
    return entry["parts"][-1] if entry["parts"] else entry


def _introduced_hero(line: str, section_title: str | None, hero_ids: dict[str, int]) -> tuple[int, str, str] | None:
    """A new or revamped hero's opening line ("New Hero: Dori - Shepherd of Smiles", "[Revamped Heroes: Maiden of the
    Glacier - Aurora]"), in a section about new or revamped heroes or naming it itself."""
    if len(line) > 90:
        return None
    words = f"{section_title or ''} {line}".lower()
    change = next((change for word, change in _SPECIAL_SECTIONS if word in words), None)
    if change is None:
        return None
    for part in _SEPARATORS.split(line.strip("[] ")):
        name = part.strip()
        hero_id = hero_ids.get(normalize_hero_name(name)) if name else None
        if hero_id is not None:
            return hero_id, name, change
    return None


def parse_patch(body: str, hero_ids: dict[str, int]) -> dict[str, Any]:
    """Sections, and in each the heroes and items that changed, with their parts and before/after lines."""
    sections: list[dict[str, Any]] = []
    section: dict[str, Any] = {"title": None, "notes": [], "entries": []}
    entry: dict[str, Any] | None = None
    for line, heading in body_lines(body):
        if heading:
            if section["notes"] or section["entries"]:
                sections.append(section)
            section, entry = {"title": line, "notes": [], "entries": []}, None
            continue
        introduced = _introduced_hero(line, section["title"], hero_ids)
        if introduced is not None:
            hero_id, name, change = introduced
            entry = {"name": name, "change": change, "hero_id": hero_id, "notes": [], "changes": [], "parts": []}
            section["entries"].append(entry)
            continue
        match = _ENTRY.match(line)
        if match:
            name, change = match.group("name").strip(), CHANGES.get(match.group("mark") or "")
            hero_id = hero_ids.get(normalize_hero_name(name))
            is_part = entry is not None and hero_id is None and (entry["hero_id"] is not None or _PART.match(name) is not None)
            if is_part:
                entry["parts"].append({"name": name, "change": change, "notes": [], "changes": []})
            else:
                entry = {"name": name, "change": change, "hero_id": hero_id, "notes": [], "changes": [], "parts": []}
                section["entries"].append(entry)
            continue
        if entry is None:
            section["notes"].append(line)
            continue
        target = _target(entry)
        if ">>" in line:
            target["changes"].append(_change(line))
        else:
            target["notes"].append(line)
    if section["notes"] or section["entries"]:
        sections.append(section)
    return {"sections": sections}


def _heroes(sections: list[dict[str, Any]]) -> list[dict[str, Any]]:
    heroes: dict[int, dict[str, Any]] = {}
    for section in sections:
        for entry in section["entries"]:
            if entry["hero_id"] is not None and entry["hero_id"] not in heroes:
                heroes[entry["hero_id"]] = {"hero_id": entry["hero_id"], "name": entry["name"], "change": entry["change"], "section": section["title"]}
    return list(heroes.values())


@ttl_cache(CACHE_SECONDS)
def _patch(version: str, lang: str) -> dict[str, Any]:
    patches = list_patches(lang)
    if not patches:
        raise _not_found(version)
    patch = patches[0] if version == "latest" else next((p for p in patches if p["version"] == version), None)
    if patch is None:
        raise _not_found(version)
    answer = fetch_news_detail(int(patch["post_id"]), lang)
    data = answer.get("data") if isinstance(answer, dict) else None
    records = data.get("records") if isinstance(data, dict) else None
    record_data = records[0].get("data") if isinstance(records, list) and records and isinstance(records[0], dict) else {}
    body = record_data.get("body") if isinstance(record_data, dict) else None
    index = get_hero_index(lang)
    parsed = parse_patch(body, index.ids_by_name) if isinstance(body, str) else {"sections": []}
    return {
        **patch,
        "brief": record_data.get("brief") if isinstance(record_data, dict) else None,
        "has_text": isinstance(body, str) and bool(body.strip()),
        "heroes": _heroes(parsed["sections"]),
        "sections": parsed["sections"],
    }


def fetch_patch(version: str, lang: str, *, hero_id: int | None = None) -> dict[str, Any]:
    patch = _patch(version, lang)
    if hero_id is not None:
        sections = [
            {**section, "notes": [], "entries": [entry for entry in section["entries"] if entry["hero_id"] == hero_id]}
            for section in patch["sections"]
        ]
        patch = {**patch, "heroes": [hero for hero in patch["heroes"] if hero["hero_id"] == hero_id], "sections": [s for s in sections if s["entries"]]}
    return {"code": 0, "message": "OK", "data": patch}
