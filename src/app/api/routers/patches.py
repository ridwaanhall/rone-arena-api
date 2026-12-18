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

_PATCH_EXAMPLE = {
    "code": 0,
    "message": "OK",
    "data": {
        **_LIST_EXAMPLE["data"]["records"][0],
        "brief": "New hero Dori, Exp Lane hero adjustments and a new Turtle.",
        "has_text": True,
        "heroes": [{"hero_id": 88, "name": "Masha", "change": "nerf", "section": "2. Hero Adjustments"}],
        "sections": [
            {
                "title": "2. Hero Adjustments",
                "notes": ["The following uses (↑) (↓) (~) to indicate Buff, Nerf, and Adjustment."],
                "entries": [
                    {
                        "name": "Masha",
                        "change": "nerf",
                        "hero_id": 88,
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
                ],
            }
        ],
    },
}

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
        "- **lang**: Language code for localized content (default: `en`).\n\n"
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
        "- **lang**: Language code for localized content (default: `en`).\n\n"
        "The response includes:\n"
        "- **version**, **title**, **date**, **cover**, **brief** and **post** (the full article).\n"
        "- **has_text**: False when the post has no written notes (some older patches are a video only).\n"
        f"- **heroes**: Every hero that changed, with its **change**: {_CHANGE_HELP}.\n"
        "- **sections**: Each section's **title**, **notes** (its text outside any entry) and **entries**: "
        "**name**, **change**, **hero_id** (`null` for items and systems), **notes**, **changes** "
        "(**text**, **stat**, **before**, **after**) and **parts** in the same shape.\n\n"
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
