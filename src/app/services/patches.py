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
PARSED_CACHE_SECONDS = 24 * 3600
# The patch notes are read from the English posts only: the Indonesian list also matches a user agreement titled
# "1.9.42 ...", and the Russian posts' hero names do not match the hero index.
SOURCE_LANG = "en"

VERSION = re.compile(r"(?<![\d.])(\d+\.\d+\.\d+)(?![\d.])")
CHANGES = {"↑": "buff", "↓": "nerf", "~": "adjust"}
_ENTRY = re.compile(r"^\[(?P<name>[^\[\]]+)\]\s*(?:\((?P<mark>[↑↓~])\))?\s*$")
# Some posts drop the brackets around a hero ("Zilong (↑)"): read as an entry only when the name is a hero.
_BARE_ENTRY = re.compile(r"^(?P<name>[A-Z][^\[\]():>]{0,30}?)\s*\((?P<mark>[↑↓~])\)\s*$")
# New and revamped heroes are introduced by a short line ending in the hero's name ("Revamped Hero: The Protector -
# Bruno"), and their parts carry no mark.
_SEPARATORS = re.compile(r"\s[-–—]\s|:\s")
_SPECIAL_SECTIONS = (("revamp", "revamp"), ("new hero", "new"))
# Parts of a hero or item: these names never start a new hero.
_PART = re.compile(r"^(passive|skill\s*\d|ultimate|attributes?|basic attack|enhanced|special|talent|skill|unique|price|hero feature)\b", re.IGNORECASE)
_BLOCK_TAGS = re.compile(r"<\s*(/?)\s*(h[1-6]|div|p|li|tr|br|table|ul|ol)\b[^>]*>", re.IGNORECASE)
_HEADING_OPEN = re.compile(r"<\s*h([1-3])\b[^>]*>", re.IGNORECASE)
_HEADING_CLOSE = re.compile(r"<\s*/\s*h[1-3]\s*>", re.IGNORECASE)
_TAG = re.compile(r"<[^>]+>")
_SPACE = re.compile(r"[ \t\u00a0\u200b]+")
_HEADING_MARK = "\x00H\x00"
_TITLE_NUMBER = re.compile(r"^\s*\d+\s*[.)]\s*")
_LIST_NUMBER = re.compile(r"^\d+\s*[.)]")
_STAT_VALUE = re.compile(r":\s*[-+(\d]")
_MARK = re.compile(r"\([↑↓~]\)")
# Older posts (1.8.78) end a hero's changes with an unmarked "Others" part, sometimes with its title on the same line
# ("Others Removed Chip's Camera Overlay Feature").
_OTHERS_PART = re.compile(r"^Others?\b\s*(?P<rest>.*)$")
_ADDED_REMOVED = re.compile(r"^(added|removed?(\s+effect)?|new effect)\s*:", re.IGNORECASE)
_KINDS = (
    ("designers", re.compile(r"designer")),
    ("mode", re.compile(r"\bmode|brawl|arcade|event mode")),
    ("hero", re.compile(r"\bhero(es)? adjust|new hero|revamp|hero balance|hero change")),
    ("battlefield", re.compile(r"battlefield|equipment|item|emblem|spell|map|jungle|economy")),
    ("system", re.compile(r"system")),
    ("events", re.compile(r"\bevent")),
)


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
def list_patches(lang: str = SOURCE_LANG) -> list[dict[str, Any]]:
    """Every patch notes post on the news page's first pages, newest first, one per version (always the English
    posts; ``lang`` is accepted and ignored, see `SOURCE_LANG`)."""
    answer = fetch_news(
        NewsChannelEnum.PATCH, search=None, tag=None, sort=NewsSortEnum.LATEST, size=PATCH_LIST_SIZE, index=1, lang=SOURCE_LANG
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


def fetch_patches(lang: str | None = None) -> dict[str, Any]:
    patches = list_patches()
    return {"code": 0, "message": "OK", "data": {"total": len(patches), "records": patches}}


def body_lines(body: str) -> list[tuple[str, str]]:
    """The post's text, one entry per block, each marked ``heading``, ``text`` or ``blank`` (an empty block: the
    posts put one before every sub-heading)."""
    text = _HEADING_OPEN.sub("\n" + _HEADING_MARK, body)
    text = _HEADING_CLOSE.sub("\n", text)
    text = _BLOCK_TAGS.sub("\n", text)
    text = html.unescape(_TAG.sub("", text))
    lines: list[tuple[str, str]] = []
    for raw in text.split("\n"):
        heading = _HEADING_MARK in raw
        line = _SPACE.sub(" ", raw.replace(_HEADING_MARK, "")).strip()
        if line:
            lines.append((line, "heading" if heading else "text"))
        elif lines and lines[-1][1] != "blank":
            lines.append(("", "blank"))
    return lines


def _is_subheading(line: str) -> bool:
    """A sub-heading ("Battlefield Effect Adjustments", "Mythical Honor Battlefield", "Brawl"): the posts write them as
    plain text after an empty block, short, with no brackets, change, list number, comma, stat or end punctuation."""
    return (
        len(line) <= 60
        and line[:1].isupper()
        and not line.startswith("[")
        and ">>" not in line
        and "," not in line
        and not line.endswith((".", ":", "!", "?", ";"))
        and _LIST_NUMBER.match(line) is None
        and _STAT_VALUE.search(line) is None
        and _MARK.search(line) is None
        and _ADDED_REMOVED.match(line) is None
    )


def section_title(title: str | None) -> str | None:
    """A heading without the post's own numbering ("2. Hero Adjustments" -> "Hero Adjustments")."""
    if title is None:
        return None
    cleaned = _TITLE_NUMBER.sub("", title).strip().rstrip(".").strip()
    return cleaned or None


def section_kind(*titles: str | None) -> str:
    """What a section is about, from its title: hero, battlefield, system, mode, designers, events or other."""
    words = " ".join(title.lower() for title in titles if title)
    for kind, pattern in _KINDS:
        if pattern.search(words):
            return kind
    return "other"


def _scope(kind: str, *titles: str | None) -> str:
    """Who a change applies to: ``all`` (normal matches), ``mythical-honor`` (the high-rank battlefield only) or
    ``mode`` (a single game mode, such as Brawl)."""
    words = " ".join(title.lower() for title in titles if title)
    if "mythical honor" in words or "mythic honor" in words:
        return "mythical-honor"
    return "mode" if kind == "mode" else "all"


def _change(line: str) -> dict[str, Any]:
    """A line ``Stat: old >> new`` split into its parts (``stat`` is None when the line names none). A line with more
    than one ``>>`` is kept whole: splitting it would pair the wrong values."""
    if line.count(">>") != 1:
        return {"text": line, "stat": None, "before": None, "after": None}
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


def _hero_variant(name: str, hero_ids: dict[str, int]) -> tuple[int | None, str | None]:
    """A marked entry named after a version of a hero ("[Classic Zilong] (↓)"): the hero and the version's word."""
    words = name.split()
    for size in (1, 2):
        if len(words) > size and len(words) - size <= 2:
            hero_id = hero_ids.get(normalize_hero_name(" ".join(words[-size:])))
            if hero_id is not None:
                return hero_id, " ".join(words[:-size])
    return None, None


def _section(title: str | None, group: str | None) -> dict[str, Any]:
    # A sub-section is the kind of its heading ("Hero Skill Description Improvements (Full Mode)" under Battlefield
    # Adjustments is not a game mode); its own title decides only when the heading says nothing.
    kind = section_kind(group) if group else "other"
    if kind == "other" or section_kind(title) == "designers":
        kind = section_kind(title)
    return {"title": title, "group": group, "kind": kind, "scope": _scope(kind, title, group), "notes": [], "entries": []}


def parse_patch(body: str, hero_ids: dict[str, int]) -> dict[str, Any]:
    """Sections, and in each the heroes and items that changed, with their parts and before/after lines.

    A heading opens a section; a sub-heading opens a section inside it, whose ``group`` is that heading. Entries never
    run on past either, so a sub-section's lines are never read as the previous hero's parts."""
    sections: list[dict[str, Any]] = []
    group: str | None = None
    section = _section(None, None)
    entry: dict[str, Any] | None = None
    after_blank = True

    def close() -> None:
        if section["notes"] or section["entries"]:
            sections.append(section)

    for line, kind in body_lines(body):
        if kind == "blank":
            after_blank = True
            continue
        was_after_blank, after_blank = after_blank, False
        if kind == "heading":
            close()
            group = section_title(line)
            section, entry = _section(group, group), None
            continue
        introduced = _introduced_hero(line, section["title"], hero_ids)
        if introduced is not None:
            hero_id, name, change = introduced
            entry = {"name": name, "change": change, "hero_id": hero_id, "variant": None, "notes": [], "changes": [], "parts": []}
            section["entries"].append(entry)
            continue
        others = _OTHERS_PART.match(line) if entry is not None and entry["hero_id"] is not None else None
        if others is not None:
            # Read before sub-headings: these posts put an empty block before every line, so "Others" would open one.
            entry["parts"].append({"name": "Others", "change": None, "notes": [others.group("rest")] if others.group("rest") else [], "changes": []})
            continue
        if entry is not None and entry["hero_id"] is not None and _PART.match(line) and _is_subheading(line):
            # An unmarked part of the hero being read ("Passive - Shadow of Styx" under a revamped hero), not a section.
            entry["parts"].append({"name": line, "change": None, "notes": [], "changes": []})
            continue
        if was_after_blank and _is_subheading(line) and section_title(line):
            close()
            section, entry = _section(section_title(line), group), None
            continue
        match = _ENTRY.match(line)
        bare = None if match else _BARE_ENTRY.match(line)
        if bare is not None:
            bare_name = bare.group("name").strip()
            # A hero, or (older posts) a part of the hero being read: "Skill 2 (↑)", "Skill 1 - Wolf Form (↑)".
            if hero_ids.get(normalize_hero_name(bare_name)) is not None or (
                entry is not None and entry["hero_id"] is not None and _PART.match(bare_name) is not None
            ):
                match = bare
        if match:
            name, change = match.group("name").strip(), CHANGES.get(match.group("mark") or "")
            hero_id, variant = hero_ids.get(normalize_hero_name(name)), None
            if hero_id is None and change is not None and _PART.match(name) is None:
                hero_id, variant = _hero_variant(name, hero_ids)
            is_part = entry is not None and hero_id is None and (entry["hero_id"] is not None or _PART.match(name) is not None)
            if is_part:
                entry["parts"].append({"name": name, "change": change, "notes": [], "changes": []})
            else:
                entry = {"name": name, "change": change, "hero_id": hero_id, "variant": variant, "notes": [], "changes": [], "parts": []}
                section["entries"].append(entry)
            continue
        if entry is None:
            section["notes"].append(line)
            continue
        target = _target(entry)
        if ">>" in line and section["scope"] != "mode":
            target["changes"].append(_change(line))
        elif ">>" in line:
            # Mode balance lines ("Damage Dealt -4%, Damage Taken: +2% >> +4%") do not split cleanly: kept as text.
            target["changes"].append({"text": line, "stat": None, "before": None, "after": None})
        else:
            target["notes"].append(line)
    close()
    return {"sections": sections}


def _heroes(sections: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Each hero once, from the section that changes them for every match first (a Mythical Honor or mode change only
    when it is the hero's only one), with the scope of that change."""
    heroes: dict[int, dict[str, Any]] = {}
    rank = {"all": 0, "mythical-honor": 1, "mode": 2}
    for section in sections:
        for entry in section["entries"]:
            hero_id = entry["hero_id"]
            if hero_id is None:
                continue
            current = heroes.get(hero_id)
            if current is not None and rank[current["scope"]] <= rank[section["scope"]]:
                continue
            heroes[hero_id] = {
                "hero_id": hero_id,
                "name": entry["name"],
                "variant": entry["variant"],
                "change": entry["change"],
                "section": section["title"],
                "scope": section["scope"],
            }
    return list(heroes.values())


@ttl_cache(PARSED_CACHE_SECONDS)
def _parsed(post_id: int) -> dict[str, Any]:
    """One post, parsed. Kept a day: a published patch notes post does not change."""
    answer = fetch_news_detail(post_id, SOURCE_LANG)
    data = answer.get("data") if isinstance(answer, dict) else None
    records = data.get("records") if isinstance(data, dict) else None
    record_data = records[0].get("data") if isinstance(records, list) and records and isinstance(records[0], dict) else {}
    body = record_data.get("body") if isinstance(record_data, dict) else None
    index = get_hero_index(SOURCE_LANG)
    sections = parse_patch(body, index.ids_by_name)["sections"] if isinstance(body, str) else []
    return {"has_text": isinstance(body, str) and bool(body.strip()), "heroes": _heroes(sections), "sections": sections}


def _find(version: str) -> dict[str, Any]:
    patches = list_patches(SOURCE_LANG)
    patch = (patches[0] if patches else None) if version == "latest" else next((p for p in patches if p["version"] == version), None)
    if patch is None:
        raise _not_found(version)
    return patch


def fetch_patch(version: str, lang: str | None = None, *, hero_id: int | None = None) -> dict[str, Any]:
    """One patch's changes. The text is always the English post: the other languages' posts are not all patch notes
    and their hero names do not match (``lang`` is accepted and ignored)."""
    patch = _find(version)
    parsed = _parsed(int(patch["post_id"]))
    result = {**patch, **parsed}
    if hero_id is not None:
        sections = [
            {**section, "notes": [], "entries": [entry for entry in section["entries"] if entry["hero_id"] == hero_id]}
            for section in parsed["sections"]
        ]
        result = {**result, "heroes": [hero for hero in parsed["heroes"] if hero["hero_id"] == hero_id], "sections": [s for s in sections if s["entries"]]}
    return {"code": 0, "message": "OK", "data": result}


def fetch_hero_patches(hero_id: int) -> dict[str, Any]:
    """Every change to one hero across the patches there are, newest first: one record per patch and section that
    names the hero. Patches are read one after another (never in parallel: the source blocks bursts), each parsed
    once a day."""
    patches = list_patches(SOURCE_LANG)
    articles = {int(p["post_id"]): _parsed(int(p["post_id"])) for p in patches}
    return hero_history(hero_id, patches, articles)


def hero_history(hero_id: int, patches: list[dict[str, Any]], articles: dict[int, dict[str, Any]]) -> dict[str, Any]:
    """Project one hero's history from the same set of articles used by the bulk collector."""
    records: list[dict[str, Any]] = []
    without_text: list[str] = []
    for patch in patches:
        parsed = articles[int(patch["post_id"])]
        if not parsed["has_text"]:
            without_text.append(patch["version"])
            continue
        for section in parsed["sections"]:
            for entry in section["entries"]:
                if entry["hero_id"] != hero_id:
                    continue
                records.append({
                    "version": patch["version"],
                    "date": patch["date"],
                    "post_id": patch["post_id"],
                    "detail": patch["detail"],
                    "section": section["title"],
                    "group": section["group"],
                    "kind": section["kind"],
                    "scope": section["scope"],
                    **{key: entry[key] for key in ("name", "variant", "change", "notes", "changes", "parts")},
                })
    oldest, newest = (patches[-1], patches[0]) if patches else (None, None)
    return {
        "code": 0,
        "message": "OK",
        "data": {
            "hero_id": hero_id,
            "total": len(records),
            "patches_checked": len(patches),
            "newest_checked": {"version": newest["version"], "date": newest["date"]} if newest else None,
            "oldest_checked": {"version": oldest["version"], "date": oldest["date"]} if oldest else None,
            "without_text": without_text,
            "records": records,
        },
    }
