from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query

from app.api.dependencies import require_api_available
from app.api.params import Lang
from app.core.enums import LanguageEnum
from app.services.heroes import require_hero_id
from app.utils.client_ip import bind_client_ip

router = APIRouter(
    prefix="/api/patches",
    tags=["news"],
    dependencies=[Depends(require_api_available), Depends(bind_client_ip)],
)

_CHANGE_HELP = "`buff` (↑), `nerf` (↓), `adjust` (~), `new` or `revamp`; `null` when the notes mark none"

_LIST_EXAMPLE = {
    "code": 0,
    "message": "OK",
    "data": {
        "total": 1,
        "records": [
            {
                "version": "2.2.38",
                "title": "2.2.38 PATCH NOTES",
                "post_id": 3774759,
                "date": 1797408000000,
                "cover": "https://akmweb.youngjoygame.com/web/gms/image/f5f8e6c24c3dd560836df725b08cf05f.jpg",
                "detail": "/api/patches/2.2.38",
                "post": "/api/news/3774759",
            }
        ],
    },
}

_ENTRY_EXAMPLE = {
    "name": "Masha",
    "change": "nerf",
    "hero_id": 88,
    "variant": None,
    "notes": ["Reduced Masha's mobility and crowd control while improving her laning strength and wave clear."],
    "changes": [],
    "parts": [
        {
            "name": "Skill 2",
            "change": "nerf",
            "notes": ["Removed Effect: Losing an HP bar no longer resets skill cooldowns."],
            "changes": [{"text": "Slow Effect: 50% for 1s >> 30% for 1.5s", "stat": "Slow Effect", "before": "50% for 1s", "after": "30% for 1.5s"}],
        }
    ],
}

_PATCH_EXAMPLE = {
    "code": 0,
    "message": "OK",
    "data": {
        **_LIST_EXAMPLE["data"]["records"][0],
        "has_text": True,
        "heroes": [{"hero_id": 88, "name": "Masha", "variant": None, "change": "nerf", "section": "Hero Adjustments", "scope": "all"}],
        "sections": [
            {
                "title": "Hero Adjustments",
                "group": "Hero Adjustments",
                "kind": "hero",
                "scope": "all",
                "notes": ["The following uses (↑) (↓) (~) to indicate Buff, Nerf, and Adjustment."],
                "entries": [_ENTRY_EXAMPLE],
            }
        ],
    },
}

SECTION_HELP = (
    "**title** (numbering dropped), **group** (the numbered heading it sits under, which is the title itself for a "
    "heading), **kind** (`hero`, `battlefield`, `mode`, `system`, `events`, `designers` or `other`) and **scope**: "
    "`all` (the regular game), `mythical-honor` (changes only at Mythical Honor and above) or `mode` (a single game "
    "mode such as Brawl)"
)

_NOT_FOUND = {
    404: {
        "description": "No patch notes for this version",
        "content": {"application/json": {"example": {"status": "error", "code": "PATCH_NOT_FOUND", "message": "No patch notes for version 1.0.0. See /api/patches for the versions there are.", "timestamp": "2026-12-18T00:00:00Z"}}},
    }
}


@router.get(
    path="",
    name="api.patches.list",
    summary="Patch list",
    description=(
        "List the game patches that have patch notes on the official news page, newest first, one per version.\n\n"
        "Query parameters:\n"
        "- **lang**: Accepted for symmetry with the other endpoints and ignored: patch notes are read from the "
        "English posts, the only language whose posts are all patch notes.\n\n"
        "Each record has the **version**, the post's **title**, **date** (milliseconds since 1970) and **cover**, "
        "**detail** (the patch's changes in this API) and **post** (the full article in `/api/news`).\n\n"
        "This endpoint is useful for:\n"
        "- Showing a patch history, or finding the version to open with `/api/patches/{version}`."
    ),
    responses={200: {"description": "Successful Response", "content": {"application/json": {"example": _LIST_EXAMPLE}}}},
)
def patches_list(lang: Lang = LanguageEnum.ENGLISH) -> object:
    from app.services.patches import fetch_patches

    return fetch_patches(lang.value)


@router.get(
    path="/{version}",
    name="api.patches.detail",
    summary="Patch notes",
    description=(
        "Get one patch's changes, read from its official patch notes: every section, and in each the heroes, items "
        "and systems that changed, with their parts (skills, attributes, passives) and each change split into "
        "before and after.\n\n"
        "Path parameters:\n"
        "- **version**: A version such as `2.2.38`, or `latest`.\n\n"
        "Query parameters:\n"
        "- **hero**: Only this hero's changes, by hero ID or name (`17`, `Fanny`).\n"
        "- **lang**: Ignored: the notes are always the English post.\n\n"
        "The response includes:\n"
        "- **version**, **title**, **date**, **cover** and **post** (the full article).\n"
        "- **has_text**: False when the post has no written notes (some older patches are a video only).\n"
        f"- **heroes**: Every hero that changed, once, with its **change** ({_CHANGE_HELP}), **section** and **scope**.\n"
        f"- **sections**: Each section's {SECTION_HELP}; its **notes** (text outside any entry) and **entries**: "
        "**name**, **change**, **hero_id** (`null` for items and systems), **variant** (the version of the hero a "
        "line is about, such as `Classic` for a Classic-mode change, else `null`), **notes**, **changes** "
        "(**text**, **stat**, **before**, **after**) and **parts** in the same shape. In a `mode` section changes "
        "stay as notes.\n\n"
        "The notes are read by their layout (`[Masha] (↓)`, `Damage: 300 >> 200`), so a line written differently is "
        "kept as a note. A version with no patch notes post answers 404 `PATCH_NOT_FOUND`.\n\n"
        "This endpoint is useful for:\n"
        "- Showing what changed for a hero in the latest patch.\n"
        "- Listing the buffs and nerfs of a patch."
    ),
    responses={200: {"description": "Successful Response", "content": {"application/json": {"example": _PATCH_EXAMPLE}}}, **_NOT_FOUND},
)
def patch_detail(
    version: Annotated[
        str,
        Path(title="Version", description="A version such as `2.2.38`, or `latest`.", pattern=r"^(latest|\d+\.\d+\.\d+)$"),
    ],
    hero: Annotated[
        str | None,
        Query(title="Hero", description="Only this hero's changes, by hero ID or name.", min_length=1, max_length=40),
    ] = None,
    lang: Lang = LanguageEnum.ENGLISH,
) -> object:
    from app.services.patches import fetch_patch

    hero_id = require_hero_id(hero, lang.value) if hero is not None else None
    return fetch_patch(version, lang.value, hero_id=hero_id)
