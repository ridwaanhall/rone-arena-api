from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query

from app.api.dependencies import require_api_available
from app.api.params import HeroIdentifier, Lang, PageIndex, PageSize, Rank, StatsDays
from app.api.lore_examples import HERO as LORE_HERO_EXAMPLE
from app.core.enums import LanguageEnum, LoreLanguageEnum, RankEnum, SortOrderEnum, HeroRoleEnum, HeroLaneEnum, WallpaperDeviceEnum
from app.core.security import UpstreamProvider
from app.schemas.heroes import HeroCollectionResponse
from app.schemas.lore import LoreResponse
from app.services.heroes import (
    HERO_LIST,
    HERO_SKILL_COMBOS,
    HERO_STATS_BY_DAYS,
    HERO_TRENDS_BY_DAYS,
    HERO_WALLPAPERS,
    SKILL_COMBOS_OBJECT,
    WALLPAPER_CHANNEL,
    fetch_hero_post,
    hero_stats_filters,
    require_hero_id,
    role_lane_filters,
)
from app.services.source import build_query, eq, has_any_of, sort_by, where
from app.utils.client_ip import bind_client_ip
from app.utils.filters import rank_code

router = APIRouter(prefix="/api", tags=["heroes"], dependencies=[Depends(require_api_available), Depends(bind_client_ip)])

RANK_SORT_FIELDS = {
    "pick_rate": "main_hero_appearance_rate",
    "ban_rate": "main_hero_ban_rate",
    "win_rate": "main_hero_win_rate",
}

WALLPAPER_RESOLUTIONS = {
    WallpaperDeviceEnum.DESKTOP: "1920x1080",
    WallpaperDeviceEnum.MOBILE: "1080x1920",
}


def _matchup_filters(hero_id: int, rank: str, *, match_type: str) -> list[dict[str, Any]]:
    """Counter (match_type "0") and compatibility (match_type "1") statistics."""
    return [eq("match_type", match_type), eq("main_heroid", hero_id), eq("bigrank", rank_code(rank))]


@router.get(
    path="/heroes",
    name="api.heroes.hero_list",
    response_model=HeroCollectionResponse,
    summary="List heroes",
    description=(
        "Retrieve a paginated list of all heroes with basic information. "
        "Supports query parameters for pagination (`size`, `index`), sorting (`order`), and localization (`lang`).\n\n"
        "Query parameters:\n"
        "- **size**: Number of items per page (minimum: 1).\n"
        "- **index**: Page index (starting from 1).\n"
        "- **order**: Sort order for results. Allowed values: `asc`, `desc`.\n"
        "- **lang**: Language code for localized content (default: `en`).\n\n"
        "The response includes hero records:\n"
        "- **records**: Array of hero entries, each containing:\n"
        "    - **data**:\n"
        "        - **hero**:\n"
        "            - **data**:\n"
        "                - **head**: Hero head image URL.\n"
        "                - **name**: Hero name.\n"
        "                - **smallmap**: Hero smallmap image URL.\n"
        "        - **hero_id**: Unique hero identifier.\n"
        "        - **relation**:\n"
        "            - **assist**:\n"
        "                - **target_hero_id**: Array of hero IDs assisted.\n"
        "            - **strong**:\n"
        "                - **target_hero_id**: Array of hero IDs this hero is strong against.\n"
        "            - **weak**:\n"
        "                - **target_hero_id**: Array of hero IDs this hero is weak against.\n\n"
        "This endpoint is useful for:\n"
        "- Displaying hero collections.\n"
        "- Browsing hero details.\n"
        "- Analyzing hero relationships (assist, strong, weak)."
    ),
    responses={
        200: {
            "description": "Successful Response",
            "content": {
                "application/json": {
                    "example": {
                        "code": 0,
                        "message": "OK",
                        "data": {
                            "records": [
                                {
                                    "data": {
                                        "hero": {
                                            "data": {
                                                "head": "https://akmweb.youngjoygame.com/web/svnres/img/mlbb/homepage_2_1_42/100_df7603c292198bf4aa7b551d401ea5c1.png",
                                                "name": "Marcel",
                                                "smallmap": "https://akmweb.youngjoygame.com/web/svnres/img/mlbb/homepage_2_1_42/100_82e5c2646276cd907f69cc800057c737.png"
                                            }
                                        },
                                        "hero_id": 132,
                                        "relation": {
                                            "assist": {
                                                "target_hero_id": [60, 121]
                                            },
                                            "strong": {
                                                "target_hero_id": [18, 38]
                                            },
                                            "weak": {
                                                "target_hero_id": [84, 83]
                                            }
                                        }
                                    }
                                }
                            ],
                            "total": 132
                        }
                    }
                }
            }
        }
    }
)
def hero_list(
    size: PageSize = 20,
    index: PageIndex = 1,
    order: Annotated[
        SortOrderEnum,
        Query(
            title="Sort Order",
            description="Sort order by hero ID.",
        )
    ] = SortOrderEnum.DESCENDING,
    lang: Lang = LanguageEnum.ENGLISH
) -> object:
    payload = build_query(
        size,
        index,
        sorts=[sort_by("hero_id", order)],
        fields=["hero_id", "hero.data.head", "hero.data.name", "hero.data.smallmap"],
    )
    return fetch_hero_post(HERO_LIST, payload, lang)


@router.get(
    path="/heroes/rank",
    name="api.heroes.hero_rank",
    response_model=HeroCollectionResponse,
    summary="Hero rank statistics",
    description=(
        "Fetch rank statistics for heroes over a specified time window. "
        "Supports query parameters for filtering by past days, rank tier, sorting, pagination, and localization.\n\n"
        "Query parameters:\n"
        "- **days**: Past day window. Allowed values: `1`, `3`, `7`, `15`, `30`.\n"
        "- **rank**: Rank filter. Allowed values: `all`, `epic`, `legend`, `mythic`, `honor`, `glory`.\n"
        "- **sort_field**: Sort field. Allowed values: `pick_rate`, `ban_rate`, `win_rate`.\n"
        "- **sort_order**: Sort order for results. Allowed values: `asc`, `desc`.\n"
        "- **size**: Number of items per page (minimum: 1).\n"
        "- **index**: Page index (starting from 1).\n"
        "- **lang**: Language code for localized content (default: `en`).\n\n"
        "The response includes hero rank statistics:\n"
        "- **records**: Array of hero entries, each containing:\n"
        "    - **data**:\n"
        "        - **main_hero**:\n"
        "            - **data**:\n"
        "                - **head**: Hero head image URL.\n"
        "                - **name**: Hero name.\n"
        "        - **main_heroid**: Unique hero identifier.\n"
        "        - **main_hero_channel**:\n"
        "            - **id**: Channel ID reference.\n"
        "        - **main_hero_appearance_rate**: Hero pick rate (appearance frequency).\n"
        "        - **main_hero_ban_rate**: Hero ban rate.\n"
        "        - **main_hero_win_rate**: Hero win rate.\n"
        "        - **sub_hero**: Array of related sub-heroes, each containing:\n"
        "            - **hero**:\n"
        "                - **data**:\n"
        "                    - **head**: Sub-hero head image URL.\n"
        "            - **heroid**: Sub-hero ID.\n"
        "            - **hero_channel**:\n"
        "                - **id**: Channel ID reference.\n"
        "            - **increase_win_rate**: Impact of sub-hero on win rate.\n\n"
        "This endpoint is useful for:\n"
        "- Analyzing hero performance trends across different ranks.\n"
        "- Tracking pick, ban, and win rates over time.\n"
        "- Understanding synergies and counters via sub-hero relationships."
    ),
    responses={
        200: {
            "description": "Successful Response",
            "content": {
                "application/json": {
                    "example": {
                        "code": 0,
                        "message": "OK",
                        "data": {
                            "records": [
                                {
                                    "data": {
                                        "main_hero": {
                                            "data": {
                                                "head": "https://akmweb.youngjoygame.com/web/svnres/img/mlbb/homepage_2_1_40/100_8143d7bbd4318d7c699908e808de885e.png",
                                                "name": "Sora"
                                            }
                                        },
                                        "main_hero_appearance_rate": 0.014228,
                                        "main_hero_ban_rate": 0.834702,
                                        "main_hero_channel": {
                                            "id": 3245715
                                        },
                                        "main_hero_win_rate": 0.506002,
                                        "main_heroid": 131,
                                        "sub_hero": [
                                            {
                                                "hero": {
                                                    "data": {
                                                        "head": "https://akmweb.youngjoygame.com/web/svnres/img/mlbb/homepage/100_6495be044c2d28106e200f6918391d54.png"
                                                    }
                                                },
                                                "hero_channel": {
                                                    "id": 2678835
                                                },
                                                "heroid": 99,
                                                "increase_win_rate": 0.061114
                                            }
                                        ]
                                    }
                                }
                            ],
                            "total": 132
                        }
                    }
                }
            }
        }
    }
)
def hero_rank(
    days: StatsDays = "1",
    rank: Rank = RankEnum.ALL,
    sort_field: Annotated[
        Literal["pick_rate", "ban_rate", "win_rate"],
        Query(
            title="Sort Field",
            description="Field to sort hero statistics.",
        )
    ] = "win_rate",
    sort_order: Annotated[
        SortOrderEnum,
        Query(
            title="Sort Order",
            description="Sort order by field.",
        )
    ] = SortOrderEnum.DESCENDING,
    size: PageSize = 20,
    index: PageIndex = 1,
    lang: Lang = LanguageEnum.ENGLISH
) -> object:
    payload = build_query(
        size,
        index,
        filters=[eq("bigrank", rank_code(rank)), eq("match_type", "0")],
        sorts=[sort_by(RANK_SORT_FIELDS[sort_field], sort_order)],
        fields=[
            "main_hero",
            "main_hero_appearance_rate",
            "main_hero_ban_rate",
            "main_hero_channel",
            "main_hero_win_rate",
            "main_heroid",
            "data.sub_hero.hero",
            "data.sub_hero.hero_channel",
            "data.sub_hero.increase_win_rate",
            "data.sub_hero.heroid",
        ],
    )
    return fetch_hero_post(HERO_STATS_BY_DAYS[days], payload, lang)


@router.get(
    path="/heroes/positions",
    name="api.heroes.hero_position",
    response_model=HeroCollectionResponse,
    summary="Heroes by role and lane",
    description=(
        "Filter heroes by their position on the map using role and lane criteria. "
        "Supports multiple query parameters for roles and lanes, along with pagination, sorting, and localization.\n\n"
        "Query parameters:\n"
        "- **role**: Role filter (multi allowed). Values: `tank`, `fighter`, `assassin`, `mage`, `marksman`, `support`.\n"
        "    Example: `role=tank&role=fighter`\n"
        "- **lane**: Lane filter (multi allowed). Values: `exp`, `mid`, `roam`, `jungle`, `gold`.\n"
        "    Example: `lane=exp&lane=mid`\n"
        "- **size**: Number of items per page (minimum: 1).\n"
        "- **index**: Page index (starting from 1).\n"
        "- **order**: Sort order for results. Allowed values: `asc`, `desc`.\n"
        "- **lang**: Language code for localized content (default: `en`).\n\n"
        "The response includes hero position data:\n"
        "- **records**: Array of hero entries, each containing:\n"
        "    - **data**:\n"
        "        - **hero**:\n"
        "            - **data**:\n"
        "                - **name**: Hero name.\n"
        "                - **smallmap**: Hero smallmap image URL.\n"
        "                - **roadsort**: Array of lane metadata objects:\n"
        "                    - **createdAt**: Creation timestamp.\n"
        "                    - **data**:\n"
        "                        - **road_sort_icon**: Lane icon URL.\n"
        "                        - **road_sort_id**: Lane ID.\n"
        "                        - **road_sort_title**: Lane title (e.g., Roam).\n"
        "                    - **updatedAt**: Last update timestamp.\n"
        "                - **sortid**: Array of role metadata objects:\n"
        "                    - **createdAt**: Creation timestamp.\n"
        "                    - **data**:\n"
        "                        - **sort_icon**: Role icon URL.\n"
        "                        - **sort_id**: Role ID.\n"
        "                        - **sort_title**: Role title (e.g., Support).\n"
        "                    - **updatedAt**: Last update timestamp.\n"
        "        - **hero_id**: Unique hero identifier.\n"
        "        - **relation**:\n"
        "            - **assist**:\n"
        "                - **target_hero_id**: Array of hero IDs assisted.\n"
        "            - **strong**:\n"
        "                - **target_hero_id**: Array of hero IDs this hero is strong against.\n"
        "            - **weak**:\n"
        "                - **target_hero_id**: Array of hero IDs this hero is weak against.\n"
        "    - **id**: Record identifier.\n\n"
        "This endpoint is useful for:\n"
        "- Building filtered hero lists.\n"
        "- Analyzing hero roles and lane assignments.\n"
        "- Understanding hero relationships (assist, strong, weak)."
    ),
    responses={
        200: {
            "description": "Successful Response",
            "content": {
                "application/json": {
                    "example": {
                        "code": 0,
                        "message": "OK",
                        "data": {
                            "records": [
                                {
                                    "data": {
                                        "hero": {
                                            "data": {
                                                "name": "Marcel",
                                                "roadsort": [
                                                    {
                                                        "_id": "66854202aa8e7f6ec4703d8f",
                                                        "caption": "辅助",
                                                        "configId": 1000035,
                                                        "createdAt": 1720009218480,
                                                        "createdUser": "nickjin",
                                                        "data": {
                                                            "_object": 1000036,
                                                            "road_sort_icon": "https://akmweb.youngjoygame.com/web/gms/image/a3dbb075b4d8186c29f02f7d47da236a.svg",
                                                            "road_sort_id": "3",
                                                            "road_sort_title": "Roam"
                                                        },
                                                        "dynamic": None,
                                                        "id": 1000037,
                                                        "linkId": [1000036],
                                                        "sort": 0,
                                                        "updatedAt": 1723022949109,
                                                        "updatedUser": "nickjin"
                                                    },
                                                    ""
                                                ],
                                                "smallmap": "https://akmweb.youngjoygame.com/web/svnres/img/mlbb/homepage_2_1_42/100_82e5c2646276cd907f69cc800057c737.png",
                                                "sortid": [
                                                    {
                                                        "_id": "6698c06a613093b976b4a97c",
                                                        "caption": "6辅助",
                                                        "configId": 1000035,
                                                        "createdAt": 1721286762785,
                                                        "createdUser": "nickjin",
                                                        "data": {
                                                            "_object": 1000040,
                                                            "sort_icon": "https://akmweb.youngjoygame.com/web/gms/image/1e4609b25a4cd63ee5a13015d4058159.png",
                                                            "sort_id": "6",
                                                            "sort_title": "support"
                                                        },
                                                        "dynamic": None,
                                                        "id": 2740666,
                                                        "linkId": [1000040],
                                                        "sort": 0,
                                                        "updatedAt": 1723023113317,
                                                        "updatedUser": "nickjin"
                                                    },
                                                    ""
                                                ]
                                            }
                                        },
                                        "hero_id": 132,
                                        "relation": {
                                            "assist": {
                                                "target_hero_id": [60, 121]
                                            },
                                            "strong": {
                                                "target_hero_id": [18, 38]
                                            },
                                            "weak": {
                                                "target_hero_id": [84, 83]
                                            }
                                        }
                                    },
                                    "id": 3280483
                                }
                            ],
                            "total": 132
                        }
                    }
                }
            }
        }
    }
)
def hero_position(
    role: Annotated[
        list[str],
        Query(
            title="Role",
            description="Filter heroes by role.",
        )
    ] = [
        HeroRoleEnum.TANK,
        HeroRoleEnum.FIGHTER,
        HeroRoleEnum.ASSASSIN,
        HeroRoleEnum.MAGE,
        HeroRoleEnum.MARKSMAN,
        HeroRoleEnum.SUPPORT,
    ],
    lane: Annotated[
        list[str],
        Query(
            title="Lane",
            description="Filter heroes by lane.",
        )
    ] = [
        HeroLaneEnum.EXP,
        HeroLaneEnum.MID,
        HeroLaneEnum.ROAM,
        HeroLaneEnum.JUNGLE,
        HeroLaneEnum.GOLD,
    ],
    size: PageSize = 20,
    index: PageIndex = 1,
    order: Annotated[
        SortOrderEnum,
        Query(
            title="Sort Order",
            description="Sort order by hero ID.",
        )
    ] = SortOrderEnum.DESCENDING,
    lang: Lang = LanguageEnum.ENGLISH
) -> object:
    payload = build_query(
        size,
        index,
        filters=role_lane_filters(role, lane),
        sorts=[sort_by("hero_id", order)],
        fields=["id", "hero_id", "hero.data.name", "hero.data.smallmap", "hero.data.sortid", "hero.data.roadsort"],
        object=[],
    )
    return fetch_hero_post(HERO_LIST, payload, lang)


# Declared before /heroes/{hero_identifier} so "wallpapers" is not read as a hero.
@router.get(
    path="/heroes/wallpapers",
    name="api.heroes.wallpapers",
    response_model=HeroCollectionResponse,
    summary="Wallpaper gallery",
    description=(
        "Browse the full official wallpaper gallery across all heroes, newest first, for desktop or mobile screens. "
        "Supports query parameters for device, pagination, and localization. "
        "For one hero's wallpapers, use `/api/heroes/{hero_identifier}/wallpapers`.\n\n"
        "Query parameters:\n"
        "- **device**: Target device: `desktop` (landscape, 1920x1080) or `mobile` (portrait, 1080x1920). Default: `desktop`.\n"
        "- **size**: Number of items per page (minimum: 1).\n"
        "- **index**: Page index (starting from 1).\n"
        "- **lang**: Language code for localized content (default: `en`).\n\n"
        "The response includes wallpaper details:\n"
        "- **records**: Array of wallpaper entries, each containing:\n"
        "    - **id**: Wallpaper record ID.\n"
        "    - **data**:\n"
        "        - **heroid**: Array of hero IDs shown in the wallpaper. Absent on event artwork without a hero.\n"
        "        - **pictures**: Array of image variants, each with **resolution**, **url**, and **md5**. "
        "Records may carry more resolutions than the requested device (e.g., 2560x1440 or 1080x2400).\n"
        "        - **skinid**: Skin label associated with the wallpaper.\n"
        "        - **author**: Publisher metadata, when present.\n"
        "        - **update_time**: Last content update time (epoch milliseconds or a date string).\n"
        "    - **createdAt** / **updatedAt**: Record timestamps.\n"
        "- **total**: Total number of wallpapers for the device.\n\n"
        "This endpoint is useful for:\n"
        "- Building a wallpaper gallery with paging.\n"
        "- Offering desktop and phone wallpaper downloads.\n"
        "- Tracking newly published artwork."
    ),
    responses={
        200: {
            "description": "Successful Response",
            "content": {
                "application/json": {
                    "example": {
                        "code": 0,
                        "message": "OK",
                        "data": {
                            "records": [
                                {
                                    "_id": "6aa8c56cc5792903680baff5",
                                    "caption": "062_kaja_skin00_壁纸3",
                                    "configId": 1000035,
                                    "createdAt": 1789445484579,
                                    "createdUser": "keiralin",
                                    "data": {
                                        "_object": 1000038,
                                        "channel": [{"key": "wallpapers", "title": "Wallpaper"}],
                                        "heroid": [111, 59],
                                        "pictures": [
                                            {
                                                "md5": "b204f61d508825f758a02bfb8ddb01d9",
                                                "resolution": "1920x1080",
                                                "url": "https://akmweb.youngjoygame.com/web/gms/image/b204f61d508825f758a02bfb8ddb01d9.jpg"
                                            },
                                            {
                                                "md5": "32de04e29c927e5cabf2eaaefc05e94a",
                                                "resolution": "2560x1440",
                                                "url": "https://akmweb.youngjoygame.com/web/gms/image/32de04e29c927e5cabf2eaaefc05e94a.jpg"
                                            },
                                            {
                                                "md5": "dfbd033880bdd0dfbf12f250b8d8b1ca",
                                                "resolution": "1080x1920",
                                                "url": "https://akmweb.youngjoygame.com/web/gms/image/dfbd033880bdd0dfbf12f250b8d8b1ca.jpg"
                                            }
                                        ],
                                        "skinid": "默认",
                                        "update_time": 1786075207000
                                    },
                                    "dynamic": None,
                                    "id": 3503336,
                                    "linkId": [1000038, 1000024],
                                    "sort": 0,
                                    "updatedAt": 1789445923840,
                                    "updatedUser": "keiralin"
                                }
                            ],
                            "total": 1143
                        }
                    }
                }
            }
        }
    }
)
def wallpapers(
    device: Annotated[
        WallpaperDeviceEnum,
        Query(
            title="Device",
            description="Target device: `desktop` (1920x1080) or `mobile` (1080x1920).",
        )
    ] = WallpaperDeviceEnum.DESKTOP,
    size: PageSize = 12,
    index: PageIndex = 1,
    lang: Lang = LanguageEnum.ENGLISH
) -> object:
    payload = build_query(
        size,
        index,
        filters=[
            has_any_of("channel", [UpstreamProvider.get_int(WALLPAPER_CHANNEL)]),
            where("pictures.resolution", "contain", WALLPAPER_RESOLUTIONS[device]),
        ],
        sorts=[],
        object=[],
    )
    return fetch_hero_post(HERO_WALLPAPERS, payload, lang)


@router.get(
    path="/heroes/{hero_identifier}",
    name="api.heroes.hero_detail",
    response_model=HeroCollectionResponse,
    summary="Hero detail",
    description=(
        "Get detailed information for a specific hero by ID or name. "
        "Supports query parameters for pagination and localization.\n\n"
        "Path parameters:\n"
        "- **hero_identifier**: Hero identifier as numeric hero ID or hero name. Accepts values like `30`, `Yi Sun-shin`, or `yisunshin`.\n\n"
        "Query parameters:\n"
        "- **size**: Number of items per page (minimum: 1).\n"
        "- **index**: Page index (starting from 1).\n"
        "- **lang**: Language code for localized content (default: `en`).\n\n"
        "The response includes hero details:\n"
        "- **records**: Array of hero entries, each containing:\n"
        "    - **createdAt**: Creation timestamp.\n"
        "    - **data**:\n"
        "        - **head**: Hero portrait image URL.\n"
        "        - **head_big**: Larger hero portrait image URL.\n"
        "        - **hero**:\n"
        "            - **data**:\n"
        "                - **heroid**: Hero ID.\n"
        "                - **name**: Hero name.\n"
        "                - **story**: Hero lore or background story.\n"
        "                - **painting**: Hero splash art image URL.\n"
        "                - **speciality**: Array of hero specialties (e.g., Support, Crowd Control).\n"
        "                - **abilityshow**: Array of ability stats.\n"
        "                - **difficulty**: Difficulty rating.\n"
        "                - **heroskilllist**: Array of skill sets, each containing:\n"
        "                    - **skilllist**: Array of skills:\n"
        "                        - **skillid**: Skill ID.\n"
        "                        - **skillname**: Skill name.\n"
        "                        - **skilldesc**: Skill description.\n"
        "                        - **skillicon**: Skill icon URL.\n"
        "                        - **skillcd&cost**: Cooldown and mana cost.\n"
        "                        - **skilltag**: Array of tags:\n"
        "                            - **tagid**: Tag ID.\n"
        "                            - **tagname**: Tag name (e.g., Burst, CC).\n"
        "                            - **tagrgb**: Tag color.\n"
        "                        - **skillvideo**: Skill video URL (if available).\n"
        "                - **roadsort**: Lane assignment metadata:\n"
        "                    - **road_sort_id**: Lane ID.\n"
        "                    - **road_sort_title**: Lane title (e.g., Mid Lane).\n"
        "                    - **road_sort_icon**: Lane icon URL.\n"
        "                - **sortid**: Role assignment metadata:\n"
        "                    - **sort_id**: Role ID.\n"
        "                    - **sort_title**: Role title (e.g., Mage).\n"
        "                    - **sort_icon**: Role icon URL.\n"
        "                - **smallmap**: Hero smallmap image URL.\n"
        "                - **squarehead**: Square portrait image URL.\n"
        "                - **squareheadbig**: Larger square portrait image URL.\n"
        "        - **hero_id**: Unique hero identifier.\n"
        "        - **relation**:\n"
        "            - **assist**:\n"
        "                - **desc**: Description of assist synergy.\n"
        "                - **target_hero_id**: Array of hero IDs assisted.\n"
        "                - **target_hero**: Array of assisted hero metadata (images).\n"
        "            - **strong**:\n"
        "                - **desc**: Description of heroes countered.\n"
        "                - **target_hero_id**: Array of hero IDs countered.\n"
        "                - **target_hero**: Array of countered hero metadata (images).\n"
        "            - **weak**:\n"
        "                - **desc**: Description of heroes that counter this hero.\n"
        "                - **target_hero_id**: Array of hero IDs that counter.\n"
        "                - **target_hero**: Array of counter hero metadata (images).\n"
        "        - **url**: Official lore or profile URL.\n\n"
        "This endpoint is useful for:\n"
        "- Displaying comprehensive hero profiles.\n"
        "- Analyzing hero abilities and skill tags.\n"
        "- Understanding hero synergies and counters.\n"
        "- Linking lane and role assignments to gameplay analysis."
    ),
    responses={
        200: {
            "description": "Successful Response",
            "content": {
                "application/json": {
                    "example": {
                        "code": 0,
                        "message": "OK",
                        "data": {
                            "records": [
                                {
                                    "_id": "65f2e280fd1bb8e47d25e07b",
                                    "caption": "096珞翊",
                                    "configId": 1000035,
                                    "createdAt": 1710416512439,
                                    "createdUser": "nickjin",
                                    "data": {
                                        "_object": 1000019,
                                        "head": "https://akmweb.youngjoygame.com/web/svnres/img/mlbb/community/100_9dc55ccd4a972b721dfb8fadfb22fa34.png",
                                        "head_big": "https://akmweb.youngjoygame.com/web/svnres/file/mlbb/homepage/100_52c14752b29b6f9039da26a50e860c5c.jpg",
                                        "hero": {
                                            "_createdAt": 1724837697935,
                                            "_id": "66ceef41af5771f18c5009e1",
                                            "_updatedAt": 1773205501411,
                                            "data": {
                                                "abilityshow": ["20", "100", "40", "50"],
                                                "difficulty": "50",
                                                "head": "https://akmweb.youngjoygame.com/web/svnres/img/mlbb/homepage/100_103541726507f5ce102689f04fe215e8.png",
                                                "heroid": 96,
                                                "heroskilllist": [
                                                    {
                                                        "skilllist": [
                                                            {
                                                                "skillcd&cost": "",
                                                                "skilldesc": "Luo Yi's skills can create <font color=\"a6aafb\">Sigils of Yin/Yang</font> on the battlefield. Each Sigil lasts up to 6s.\nSigils of opposite attributes will trigger <font color=\"a6aafb\">Yin-Yang Reaction</font> when they are within a certain distance, dealing 300 (+25*Hero Level) <font color=\"62f8fe\">(+190% Total Magic Power)</font> <font color=\"7f62fe\">Magic Damage</font> to the marked enemies, stunning them for 0.3s, and pulling them toward each other.\nEach time Luo Yi applies a new Sigil to a marked enemy, she gains a 300 (+10*Hero Level) <font color=\"62f8fe\">(+150% Total Magic Power)</font> shield (up to 3 stacks) and 50% extra Movement Speed that decays over 2s.",
                                                                "skillicon": "https://akmweb.youngjoygame.com/web/svnres/img/mlbb/homepage/100_55ccda55cadbf28d972b7878c6ed14fe.png",
                                                                "skillid": 9650,
                                                                "skillname": "Duality",
                                                                "skilltag": [
                                                                    {
                                                                        "tagid": 31,
                                                                        "tagname": "Burst",
                                                                        "tagrgb": "199,121,85"
                                                                    },
                                                                    {
                                                                        "tagid": 21,
                                                                        "tagname": "CC",
                                                                        "tagrgb": "205,93,109"
                                                                    }
                                                                ],
                                                                "skillvideo": ""
                                                            }
                                                        ],
                                                        "skilllistid": "961"
                                                    }
                                                ],
                                                "heroskin": None,
                                                "name": "Luo Yi",
                                                "painting": "https://akmweb.youngjoygame.com/web/svnres/img/mlbb/homepage/100_e8f1e6dd0d7864b66bda10ef65242dd6.png",
                                                "recommendlevel": ["3", "1", "2"],
                                                "recommendlevellabel": "3-1-2",
                                                "recommendmasterplan": [],
                                                "roadsort": [
                                                    {
                                                        "_id": "66854225aa8e7f6ec4703d93",
                                                        "caption": "中路",
                                                        "configId": 1000035,
                                                        "createdAt": 1720009253985,
                                                        "createdUser": "nickjin",
                                                        "data": {
                                                            "_object": 1000036,
                                                            "road_sort_icon": "https://akmweb.youngjoygame.com/web/gms/image/facab1eacb218d767b5acb80304bfafd.svg",
                                                            "road_sort_id": "2",
                                                            "road_sort_title": "Mid Lane"
                                                        },
                                                        "dynamic": None,
                                                        "id": 2732084,
                                                        "linkId": [1000036],
                                                        "sort": 0,
                                                        "updatedAt": 1723022943932,
                                                        "updatedUser": "nickjin"
                                                    },
                                                    ""
                                                ],
                                                "roadsorticon1": "https://akmweb.youngjoygame.com/web/svnres/img/mlbb/homepage/100_1b414d1631fc57199315b998064c6722.png",
                                                "roadsorticon2": "",
                                                "roadsortlabel": ["Mid Lane", ""],
                                                "smallmap": "https://akmweb.youngjoygame.com/web/svnres/img/mlbb/homepage/100_74fe63bd31cc092aed923543a115b7bd.png",
                                                "sorticon1": "https://akmweb.youngjoygame.com/web/svnres/img/mlbb/homepage/100_50fbe091cc66ff01cef0fa6b82872510.png",
                                                "sorticon2": "",
                                                "sortid": [
                                                    {
                                                        "_id": "6698c015613093b976b4a974",
                                                        "caption": "4法师",
                                                        "configId": 1000035,
                                                        "createdAt": 1721286677393,
                                                        "createdUser": "nickjin",
                                                        "data": {
                                                            "_object": 1000040,
                                                            "sort_icon": "https://akmweb.youngjoygame.com/web/gms/image/1c6985dd0caec2028ccb6d1b8ca95e0f.png",
                                                            "sort_id": "4",
                                                            "sort_title": "mage"
                                                        },
                                                        "dynamic": None,
                                                        "id": 2740663,
                                                        "linkId": [1000040],
                                                        "sort": 0,
                                                        "updatedAt": 1723023128824,
                                                        "updatedUser": "nickjin"
                                                    },
                                                    ""
                                                ],
                                                "sortlabel": ["Mage", ""],
                                                "speciality": ["Support", "Crowd Control"],
                                                "squarehead": "https://akmweb.youngjoygame.com/web/svnres/file/mlbb/homepage/100_45ed52f05d2288e0c87ca858d7f66f23.jpg",
                                                "squareheadbig": "https://akmweb.youngjoygame.com/web/svnres/file/mlbb/homepage/100_52c14752b29b6f9039da26a50e860c5c.jpg",
                                                "story": "Seeking to revive an ancient past, she is the sole being who has mastered the secrets of Yin and Yang.",
                                                "tale": ""
                                            },
                                            "id": 100465,
                                            "sourceId": 1000043
                                        },
                                        "hero_id": 96,
                                        "relation": {
                                            "assist": {
                                                "desc": "Luo Yi works best with Junglers who are often looking for fights around the map, such as Aamon and Karina, because she can use her Ultimate to cut down their travel time.",
                                                "target_hero": [
                                                    {
                                                        "data": {
                                                            "head": "https://akmweb.youngjoygame.com/web/svnres/img/mlbb/homepage/100_b3a7602fe7ffd1e54bf8ea79ceadfa72.png"
                                                        }
                                                    }
                                                ],
                                                "target_hero_id": [109, 8, 0]
                                            },
                                            "strong": {
                                                "desc": "Luo Yi counters heroes with low mobility such as Eudora and Gord because they are easy targets for her Sigils and Yin-Yang Reactions.",
                                                "target_hero": [
                                                    {
                                                        "data": {
                                                            "head": "https://akmweb.youngjoygame.com/web/svnres/img/mlbb/homepage_2_1_42/100_87b2a655b254c136dce8976e21935a80.png"
                                                        }
                                                    }
                                                ],
                                                "target_hero_id": [15, 23, 0, 0]
                                            },
                                            "weak": {
                                                "desc": "Luo Yi is countered by Fighters or Tanks with high HP recovery like Uranus and Fredrinn because she can't deal enough damage to finish them off quickly.",
                                                "target_hero": [
                                                    {
                                                        "data": {
                                                            "head": "https://akmweb.youngjoygame.com/web/svnres/img/mlbb/homepage/100_2e15a0a506aaecd9b3de40a8cc9f7ec7.png"
                                                        }
                                                    }
                                                ],
                                                "target_hero_id": [59, 117, 0, 0]
                                            }
                                        },
                                        "url": "https://play.mobilelegends.com/lore/hero/LuoYi"
                                    },
                                    "dynamic": None,
                                    "id": 2678832,
                                    "linkId": [1000019],
                                    "sort": 0,
                                    "updatedAt": 1726805352355,
                                    "updatedUser": "nickjin"
                                }
                            ],
                            "total": 1
                        }
                    }
                }
            }
        }
    }
)
def hero_detail(
    hero_identifier: HeroIdentifier,
    size: PageSize = 20,
    index: PageIndex = 1,
    lang: Lang = LanguageEnum.ENGLISH
) -> object:
    hero_id = require_hero_id(hero_identifier, lang)
    payload = build_query(size, index, filters=[eq("hero_id", hero_id)], sorts=[], object=[])
    return fetch_hero_post(HERO_LIST, payload, lang)


@router.get(
    path="/heroes/{hero_identifier}/lore",
    name="api.heroes.hero_lore",
    response_model=LoreResponse,
    summary="Hero lore",
    description=(
        "Get a hero's story from the game's lore site by hero ID or name: the same answer as "
        "`/api/lore/heroes/{slug}`, without looking up the slug first.\n\n"
        "Path parameters:\n"
        "- **hero_identifier**: Hero identifier as numeric hero ID or hero name. Accepts values like `1`, `Miya` or `luoyi`.\n\n"
        "Query parameters:\n"
        "- **lang**: Language of the story: `en` (default), `id`, `ms` (Malay), `pt` (Portuguese) or `es`.\n\n"
        "The response includes the hero's biography (**content**), **chapters**, **quote**, **voice**, **role**, "
        "**relations**, **regions** and **images**; see `/api/lore/heroes/{slug}`. A hero without a story page "
        "answers 404 `LORE_NOT_FOUND`.\n\n"
        "This endpoint is useful for:\n"
        "- Showing a hero's story next to their stats."
    ),
    responses={
        200: {"description": "Successful Response", "content": {"application/json": {"example": LORE_HERO_EXAMPLE}}},
        404: {
            "description": "No story for this hero",
            "content": {"application/json": {"example": {"status": "error", "code": "LORE_NOT_FOUND", "message": "A story for hero '130' was not found in the lore.", "timestamp": "2026-12-17T00:00:00Z"}}},
        },
    },
)
def hero_lore(
    hero_identifier: HeroIdentifier,
    lang: Annotated[
        LoreLanguageEnum,
        Query(title="Language", description="Language of the story: `en`, `id`, `ms` (Malay), `pt` or `es`."),
    ] = LoreLanguageEnum.ENGLISH,
) -> object:
    # The hero data is always read in English (the same query as `/api/heroes/{hero}`, so it shares that cache):
    # only its lore address is needed, and that does not change with the language.
    hero_id = require_hero_id(hero_identifier, LanguageEnum.ENGLISH.value)
    payload = build_query(20, 1, filters=[eq("hero_id", hero_id)], sorts=[], object=[])
    detail = fetch_hero_post(HERO_LIST, payload, LanguageEnum.ENGLISH.value)
    from app.services.lore import fetch_story_for_hero  # first use only, see `api/routers/lore.py`

    return fetch_story_for_hero(detail, hero_identifier, lang)


_VOICE_EXAMPLE = {
    "code": 0,
    "message": "OK",
    "data": {
        "hero_id": 17,
        "name": "Fanny",
        "title": "Blade Dancer",
        "quote": "Sir, what's your command?",
        "audio": "https://audio.example.test/fanny.mp3",
        "audio_format": "mp3",
        "lore": "/api/heroes/17/lore",
        "url": "https://play.mobilelegends.com/lore/hero/Fanny",
    },
}


_HERO_PATCHES_EXAMPLE = {
    "code": 0,
    "message": "OK",
    "data": {
        "hero_id": 88,
        "total": 1,
        "patches_checked": 12,
        "newest_checked": {"version": "2.2.38", "date": 1797408000000},
        "oldest_checked": {"version": "1.8.56", "date": 1705276800000},
        "without_text": ["1.9.90"],
        "records": [
            {
                "version": "2.2.38",
                "date": 1797408000000,
                "post_id": 3774759,
                "detail": "/api/patches/2.2.38",
                "section": "Hero Adjustments",
                "group": "Hero Adjustments",
                "kind": "hero",
                "scope": "all",
                "name": "Masha",
                "variant": None,
                "change": "nerf",
                "notes": ["Reduced Masha's mobility and crowd control while improving her laning strength and wave clear."],
                "changes": [],
                "parts": [
                    {
                        "name": "Skill 2",
                        "change": "nerf",
                        "notes": [],
                        "changes": [{"text": "Slow Effect: 50% for 1s >> 30% for 1.5s", "stat": "Slow Effect", "before": "50% for 1s", "after": "30% for 1.5s"}],
                    }
                ],
            }
        ],
    },
}


@router.get(
    path="/heroes/{hero_identifier}/patches",
    name="api.heroes.hero_patches",
    summary="Hero patch history",
    description=(
        "Get every change to one hero across the official patch notes, newest first, in one request: the "
        "entries of `/api/patches/{version}?hero=` from every patch.\n\n"
        "Path parameters:\n"
        "- **hero_identifier**: Hero identifier as numeric hero ID or hero name. Accepts values like `1`, `Miya` or `luoyi`.\n\n"
        "The response includes:\n"
        "- **total**: How many records there are, and **records**: one per patch and section that changes the hero, "
        "with the patch's **version**, **date**, **post_id** and **detail**; the section's **section**, **group**, "
        "**kind** and **scope** (`all`, `mythical-honor` or `mode`); and the entry's **name**, **variant**, "
        "**change**, **notes**, **changes** and **parts**, as in `/api/patches/{version}`.\n"
        "- **patches_checked**, **newest_checked** and **oldest_checked**: the patches read. Only patches with notes "
        "on the official news page are known, so an empty list means no change in those, not never.\n"
        "- **without_text**: Versions whose post has no written notes.\n\n"
        "The notes are always the English posts. An unknown hero answers 404 `RESOURCE_NOT_FOUND`.\n\n"
        "This endpoint is useful for:\n"
        "- Showing a hero's buffs and nerfs over time on a hero page."
    ),
    responses={200: {"description": "Successful Response", "content": {"application/json": {"example": _HERO_PATCHES_EXAMPLE}}}},
)
def hero_patches(hero_identifier: HeroIdentifier) -> object:
    from app.services.patches import fetch_hero_patches  # first use only, like the patches router

    return fetch_hero_patches(require_hero_id(hero_identifier, LanguageEnum.ENGLISH.value))


@router.get(
    path="/heroes/{hero_identifier}/voice",
    name="api.heroes.hero_voice",
    summary="Hero voice line",
    description=(
        "Get a hero's voice line from the game's lore site: the line as text and a link to its recording.\n\n"
        "Path parameters:\n"
        "- **hero_identifier**: Hero identifier as numeric hero ID or hero name. Accepts values like `1`, `Miya` or `luoyi`.\n\n"
        "Query parameters:\n"
        "- **lang**: Language of the line: `en` (default), `id`, `ms` (Malay), `pt` (Portuguese) or `es`. The recording "
        "is the same in every language, and some lines are only written in English.\n\n"
        "The response includes:\n"
        "- **hero_id**, **name** and **title**: The hero, as the lore site names them.\n"
        "- **quote**: The voice line as text.\n"
        "- **audio**: Link to the recording (`null` when the hero has none), and **audio_format**.\n"
        "- **lore**: The hero's full story in this API, and **url**: the story on the lore site.\n\n"
        "A hero without a story page answers 404 `LORE_NOT_FOUND`.\n\n"
        "This endpoint is useful for:\n"
        "- Playing a hero's line on a hero page or in a quiz."
    ),
    responses={
        200: {"description": "Successful Response", "content": {"application/json": {"example": _VOICE_EXAMPLE}}},
        404: {
            "description": "No story for this hero",
            "content": {"application/json": {"example": {"status": "error", "code": "LORE_NOT_FOUND", "message": "A story for hero '130' was not found in the lore.", "timestamp": "2026-12-17T00:00:00Z"}}},
        },
    },
)
def hero_voice(
    hero_identifier: HeroIdentifier,
    lang: Annotated[
        LoreLanguageEnum,
        Query(title="Language", description="Language of the line: `en`, `id`, `ms` (Malay), `pt` or `es`."),
    ] = LoreLanguageEnum.ENGLISH,
) -> object:
    hero_id = require_hero_id(hero_identifier, LanguageEnum.ENGLISH.value)
    story = hero_lore(hero_identifier, lang)
    return voice_from_story(hero_id, story)


def voice_from_story(hero_id: int, story: object) -> object:
    """The public API and the private collector use the same voice projection."""
    data = story.get("data") if isinstance(story, dict) else None
    if not isinstance(data, dict):
        return story
    audio = data.get("voice") if isinstance(data.get("voice"), str) and data.get("voice") else None
    extension = audio.rsplit(".", 1)[-1].split("?", 1)[0].lower() if audio and "." in audio.rsplit("/", 1)[-1] else None
    name = data.get("name")
    title = data.get("title")
    return {
        "code": 0,
        "message": "OK",
        "data": {
            "hero_id": hero_id,
            # The lore site writes names and titles in capitals ("FANNY", "BLADE DANCER").
            "name": name.title() if isinstance(name, str) and name.isupper() else name,
            "title": title.title() if isinstance(title, str) and title.isupper() else title,
            "quote": data.get("quote"),
            "audio": audio,
            "audio_format": extension if extension and extension.isalnum() and len(extension) <= 4 else None,
            "lore": f"/api/heroes/{hero_id}/lore",
            "url": data.get("url"),
        },
    }


@router.get(
    path="/heroes/{hero_identifier}/stats",
    name="api.heroes.hero_detail_stats",
    response_model=HeroCollectionResponse,
    summary="Hero statistics",
    description=(
        "Get detailed statistics for a specific hero by ID or name. "
        "Supports query parameters for rank tier, pagination, and localization.\n\n"
        "Path parameters:\n"
        "- **hero_identifier**: Hero identifier as numeric hero ID or hero name. Accepts values like `30`, `Yi Sun-shin`, or `yisunshin`.\n\n"
        "Query parameters:\n"
        "- **rank**: Rank filter. Allowed values: `all`, `epic`, `legend`, `mythic`, `honor`, `glory`.\n"
        "- **size**: Number of items per page (minimum: 1).\n"
        "- **index**: Page index (starting from 1).\n"
        "- **lang**: Language code for localized content (default: `en`).\n\n"
        "The response includes hero statistics:\n"
        "- **records**: Array of hero entries, each containing:\n"
        "    - **data**:\n"
        "        - **main_hero**:\n"
        "            - **data**:\n"
        "                - **head**: Hero portrait image URL.\n"
        "                - **name**: Hero name.\n"
        "        - **main_heroid**: Hero ID.\n"
        "        - **main_hero_channel**:\n"
        "            - **id**: Channel ID reference.\n"
        "        - **main_hero_appearance_rate**: Hero pick rate (appearance frequency).\n"
        "        - **main_hero_ban_rate**: Hero ban rate.\n"
        "        - **main_hero_win_rate**: Hero win rate.\n"
        "        - **sub_hero**: Array of synergy heroes, each containing:\n"
        "            - **heroid**: Sub-hero ID.\n"
        "            - **hero_win_rate**: Sub-hero win rate.\n"
        "            - **hero_appearance_rate**: Sub-hero pick rate.\n"
        "            - **increase_win_rate**: Impact of sub-hero on win rate.\n"
        "            - **hero_channel**:\n"
        "                - **id**: Channel ID reference.\n"
        "            - **hero**:\n"
        "                - **data**:\n"
        "                    - **head**: Sub-hero portrait image URL.\n"
        "            - **min_win_rate6**: Win rate in matches ≤ 6 minutes, (`min_win_rate6*100`%).\n"
        "            - **min_win_rate6_8**: Win rate in matches 6-8 minutes, (`min_win_rate6_8*100`%).\n"
        "            - **min_win_rate8_10**: Win rate in matches 8-10 minutes, (`min_win_rate8_10*100`%).\n"
        "            - **min_win_rate10_12**: Win rate in matches 10-12 minutes, (`min_win_rate10_12*100`%).\n"
        "            - **min_win_rate12_14**: Win rate in matches 12-14 minutes, (`min_win_rate12_14*100`%).\n"
        "            - **min_win_rate14_16**: Win rate in matches 14-16 minutes, (`min_win_rate14_16*100`%).\n"
        "            - **min_win_rate16_18**: Win rate in matches 16-18 minutes, (`min_win_rate16_18*100`%).\n"
        "            - **min_win_rate18_20**: Win rate in matches 18-20 minutes, (`min_win_rate18_20*100`%).\n"
        "            - **min_win_rate20**: Win rate in matches ≥ 20 minutes, (`min_win_rate20*100`%).\n"
        "        - **sub_hero_last**: Array of negative synergy heroes, each containing:\n"
        "            - **heroid**: Sub-hero ID.\n"
        "            - **hero_win_rate**: Sub-hero win rate.\n"
        "            - **hero_appearance_rate**: Sub-hero pick rate.\n"
        "            - **increase_win_rate**: Negative impact on win rate.\n"
        "            - **min_win_rate6** through **min_win_rate20**: Win rate breakdown across match durations.\n\n"
        "This endpoint is useful for:\n"
        "- Analyzing hero performance trends across different ranks.\n"
        "- Tracking pick, ban, and win rates.\n"
        "- Understanding synergy with other heroes.\n"
        "- Identifying counters and negative synergies across match durations."
    ),
    responses={
        200: {
            "description": "Successful Response",
            "content": {
                "application/json": {
                    "example": {
                        "code": 0,
                        "message": "OK",
                        "data": {
                            "records": [
                                {
                                    "_createdAt": 1724837698515,
                                    "_id": "66ceef43af5771f18c501841",
                                    "_updatedAt": 1774970102297,
                                    "data": {
                                        "bigrank": "101",
                                        "camp_type": "1",
                                        "main_hero": {
                                            "data": {
                                                "head": "https://akmweb.youngjoygame.com/web/svnres/img/mlbb/homepage/100_da894b37bfb5cadb32307f371f31918a.png",
                                                "name": "Miya"
                                            }
                                        },
                                        "main_hero_appearance_rate": 0.024029,
                                        "main_hero_ban_rate": 0.030362,
                                        "main_hero_channel": {
                                            "id": 2667597
                                        },
                                        "main_hero_win_rate": 0.501098,
                                        "main_heroid": 1,
                                        "match_type": "1",
                                        "sub_hero": [
                                            {
                                                "hero": {
                                                    "data": {
                                                        "head": "https://akmweb.youngjoygame.com/web/svnres/img/mlbb/homepage_1_9_642/100_c472fe0233e5ef84a3ac9ba4a229d09f.png"
                                                    }
                                                },
                                                "hero_appearance_rate": 0.005875,
                                                "hero_channel": {
                                                    "id": 2678840
                                                },
                                                "hero_index": 1,
                                                "hero_win_rate": 0.559063,
                                                "heroid": 104,
                                                "increase_win_rate": 0.023307,
                                                "min_win_rate10_12": 0.597996,
                                                "min_win_rate12_14": 0.587859,
                                                "min_win_rate14_16": 0.588737,
                                                "min_win_rate16_18": 0.586709,
                                                "min_win_rate18_20": 0.588967,
                                                "min_win_rate20": 0.565267,
                                                "min_win_rate6": 1,
                                                "min_win_rate6_8": 0.481586,
                                                "min_win_rate8_10": 0.519894
                                            }
                                        ],
                                        "sub_hero_last": [
                                            {
                                                "hero_appearance_rate": 0.001634,
                                                "hero_index": 1,
                                                "hero_win_rate": 0.473376,
                                                "heroid": 89,
                                                "increase_win_rate": -0.088744,
                                                "min_win_rate10_12": 0.356784,
                                                "min_win_rate12_14": 0.345992,
                                                "min_win_rate14_16": 0.348178,
                                                "min_win_rate16_18": 0.433333,
                                                "min_win_rate18_20": 0.505051,
                                                "min_win_rate20": 0.50289,
                                                "min_win_rate6": 1,
                                                "min_win_rate6_8": 0.1,
                                                "min_win_rate8_10": 0.18
                                            }
                                        ]
                                    },
                                    "id": 103638,
                                    "sourceId": 1000025
                                }
                            ],
                            "total": 1
                        }
                    }
                }
            }
        }
    }
)
def hero_detail_stats(
    hero_identifier: HeroIdentifier,
    rank: Rank = RankEnum.ALL,
    size: PageSize = 20,
    index: PageIndex = 1,
    lang: Lang = LanguageEnum.ENGLISH
) -> object:
    hero_id = require_hero_id(hero_identifier, lang)
    payload = build_query(size, index, filters=hero_stats_filters(hero_id, rank, match_type="1"), sorts=[])
    return fetch_hero_post(HERO_STATS_BY_DAYS["1"], payload, lang)


@router.get(
    path="/heroes/{hero_identifier}/skill-combos",
    name="api.heroes.hero_skill_combo",
    response_model=HeroCollectionResponse,
    summary="Hero skill combos",
    description=(
        "Get the most effective skill combos for a specific hero by ID or name. "
        "Supports query parameters for pagination and localization.\n\n"
        "Path parameters:\n"
        "- **hero_identifier**: Hero identifier as numeric hero ID or hero name. Accepts values like `30`, `Yi Sun-shin`, or `yisunshin`.\n\n"
        "Query parameters:\n"
        "- **size**: Number of items per page (minimum: 1).\n"
        "- **index**: Page index (starting from 1).\n"
        "- **lang**: Language code for localized content (default: `en`).\n\n"
        "The response includes hero skill combo details:\n"
        "- **records**: Array of combo entries, each containing:\n"
        "    - **createdAt**: Creation timestamp.\n"
        "    - **data**:\n"
        "        - **hero_id**: Hero ID.\n"
        "        - **title**: Combo title (e.g., 'TEAMFIGHT COMBOS').\n"
        "        - **desc**: Descriptive instructions on how to execute the combo "
        "(e.g., laning phase or teamfight scenarios).\n"
        "        - **skill_id**: Array of skills in recommended sequence, each containing:\n"
        "            - **skillid**: Skill ID.\n"
        "            - **skillicon**: Skill icon URL.\n"
        "    - **updatedAt**: Last update timestamp.\n\n"
        "This endpoint is useful for:\n"
        "- Guiding players on optimal skill usage patterns.\n"
        "- Teaching effective combos for laning and teamfight scenarios.\n"
        "- Helping maximize hero performance in different situations."
    ),
    responses={
        200: {
            "description": "Successful Response",
            "content": {
                "application/json": {
                    "example": {
                        "code": 0,
                        "message": "OK",
                        "data": {
                            "records": [
                                {
                                    "_id": "661fffbc17071f48448b1f76",
                                    "caption": "弥亚",
                                    "configId": 1000035,
                                    "createdAt": 1713373116184,
                                    "createdUser": "rubickguo",
                                    "data": {
                                        "_object": 1000022,
                                        "desc": "In teamfights, use Miya's Ultimate first to conceal herself, then find an ideal position to attack the enemy and quickly stack her Passive. Utilize her 2nd Skill to immobilize the enemy and activate her 1st Skill to enhance her Basic Attacks to hit multiple targets at once.",
                                        "hero_id": 1,
                                        "skill_id": [
                                            {
                                                "_createdAt": 1730960697288,
                                                "_id": "672c5d399d856a6db37d936a",
                                                "_updatedAt": 1758787887535,
                                                "data": {
                                                    "skillicon": "https://akmweb.youngjoygame.com/web/svnres/img/mlbb/homepage/100_361546d795e6df7029a1cf1252e57ac8.png",
                                                    "skillid": 130
                                                },
                                                "id": 109690,
                                                "sourceId": 1000045
                                            }
                                        ],
                                        "title": "TEAMFIGHT COMBOS"
                                    },
                                    "dynamic": None,
                                    "id": 2694856,
                                    "linkId": [1000022],
                                    "sort": 0,
                                    "updatedAt": 1713373219943,
                                    "updatedUser": "rubickguo"
                                }
                            ],
                            "total": 2
                        }
                    }
                }
            }
        }
    }
)
def hero_skill_combo(
    hero_identifier: HeroIdentifier,
    size: PageSize = 20,
    index: PageIndex = 1,
    lang: Lang = LanguageEnum.ENGLISH
) -> object:
    hero_id = require_hero_id(hero_identifier, lang)
    payload = build_query(size, index, filters=[eq("hero_id", hero_id)], sorts=[], object=[UpstreamProvider.get_int(SKILL_COMBOS_OBJECT)])
    return fetch_hero_post(HERO_SKILL_COMBOS, payload, lang)


@router.get(
    path="/heroes/{hero_identifier}/wallpapers",
    name="api.heroes.hero_wallpapers",
    response_model=HeroCollectionResponse,
    summary="Hero wallpapers",
    description=(
        "Get official wallpapers for a specific hero by ID or name, for desktop or mobile screens. "
        "Supports query parameters for device, pagination, and localization.\n\n"
        "Path parameters:\n"
        "- **hero_identifier**: Hero identifier as numeric hero ID or hero name. Accepts values like `133`, `Hirara`, or `hirara`.\n\n"
        "Query parameters:\n"
        "- **device**: Target device: `desktop` (landscape, 1920x1080) or `mobile` (portrait, 1080x1920). Default: `desktop`.\n"
        "- **size**: Number of items per page (minimum: 1).\n"
        "- **index**: Page index (starting from 1).\n"
        "- **lang**: Language code for localized content (default: `en`).\n\n"
        "The response includes hero wallpaper details:\n"
        "- **records**: Array of wallpaper entries, each containing:\n"
        "    - **createdAt**: Creation timestamp.\n"
        "    - **data**:\n"
        "        - **heroid**: Array of hero IDs shown in the wallpaper (all heroes for event artwork).\n"
        "        - **pictures**: Array of image variants, each with **resolution**, **url**, and **md5**. "
        "Records may carry more resolutions than the requested device (e.g., 2560x1440 or 1080x2400).\n"
        "        - **skinid**: Skin label associated with the wallpaper.\n"
        "        - **channel**: Wallpaper channel metadata.\n"
        "        - **update_time**: Last content update time.\n"
        "    - **updatedAt**: Last update timestamp.\n"
        "- **total**: Total number of matching wallpapers.\n\n"
        "This endpoint is useful for:\n"
        "- Building hero galleries and fan sites.\n"
        "- Offering desktop and phone wallpaper downloads.\n"
        "- Showcasing hero artwork in apps and dashboards."
    ),
    responses={
        200: {
            "description": "Successful Response",
            "content": {
                "application/json": {
                    "example": {
                        "code": 0,
                        "message": "OK",
                        "data": {
                            "records": [
                                {
                                    "_id": "6a916bf0ccf5de989be67a72",
                                    "caption": "133_hirara_壁纸1",
                                    "configId": 1000035,
                                    "createdAt": 1787915248833,
                                    "createdUser": "v_zhoujie",
                                    "data": {
                                        "_object": 1000038,
                                        "channel": [{"key": "wallpapers", "title": "Wallpaper"}],
                                        "heroid": [133],
                                        "pictures": [
                                            {
                                                "md5": "a8ab2694c67a5eb081d4cd19d727e4b3",
                                                "resolution": "1920x1080",
                                                "url": "https://akmweb.youngjoygame.com/web/gms/image/a8ab2694c67a5eb081d4cd19d727e4b3.jpg"
                                            },
                                            {
                                                "md5": "bbf9cd2d3e8fa721f98e2084f9160bd7",
                                                "resolution": "2560x1440",
                                                "url": "https://akmweb.youngjoygame.com/web/gms/image/bbf9cd2d3e8fa721f98e2084f9160bd7.jpg"
                                            }
                                        ],
                                        "skinid": "壁纸1",
                                        "update_time": "2026-06-24 20:10:04"
                                    },
                                    "dynamic": None,
                                    "id": 3497973,
                                    "linkId": [1000038, 1000024],
                                    "sort": 0,
                                    "updatedAt": 1787915248833,
                                    "updatedUser": "v_zhoujie"
                                }
                            ],
                            "total": 6
                        }
                    }
                }
            }
        }
    }
)
def hero_wallpapers(
    hero_identifier: HeroIdentifier,
    device: Annotated[
        WallpaperDeviceEnum,
        Query(
            title="Device",
            description="Target device: `desktop` (1920x1080) or `mobile` (1080x1920).",
        )
    ] = WallpaperDeviceEnum.DESKTOP,
    size: PageSize = 12,
    index: PageIndex = 1,
    lang: Lang = LanguageEnum.ENGLISH
) -> object:
    hero_id = require_hero_id(hero_identifier, lang)
    payload = build_query(
        size,
        index,
        filters=[
            has_any_of("heroid", [str(hero_id)]),
            has_any_of("channel", [UpstreamProvider.get_int(WALLPAPER_CHANNEL)]),
            where("pictures.resolution", "contain", WALLPAPER_RESOLUTIONS[device]),
        ],
        sorts=[],
        object=[],
    )
    return fetch_hero_post(HERO_WALLPAPERS, payload, lang)


@router.get(
    path="/heroes/{hero_identifier}/trends",
    name="api.heroes.hero_rate",
    response_model=HeroCollectionResponse,
    summary="Hero performance trends",
    description=(
        "Get rate trends for a specific hero by ID or name over a specified time window. "
        "Supports query parameters for rank tier, past days window, pagination, and localization.\n\n"
        "Path parameters:\n"
        "- **hero_identifier**: Hero identifier as numeric hero ID or hero name. Accepts values like `30`, `Yi Sun-shin`, or `yisunshin`.\n\n"
        "Query parameters:\n"
        "- **rank**: Rank filter. Allowed values: `all`, `epic`, `legend`, `mythic`, `honor`, `glory`.\n"
        "- **past-days**: Rate window in days. Allowed values: `7`, `15`, `30`.\n"
        "- **size**: Number of items per page (minimum: 1).\n"
        "- **index**: Page index (starting from 1).\n"
        "- **lang**: Language code for localized content (default: `en`).\n\n"
        "The response includes hero rate trend data:\n"
        "- **records**: Array of hero entries, each containing:\n"
        "    - **data**:\n"
        "        - **main_heroid**: Hero ID.\n"
        "        - **bigrank**: Rank tier identifier.\n"
        "        - **camp_type**: Camp type indicator.\n"
        "        - **match_type**: Match type indicator.\n"
        "        - **win_rate**: Array of daily statistics, each containing:\n"
        "            - **date**: Date of record.\n"
        "            - **app_rate**: Appearance rate (pick frequency).\n"
        "            - **ban_rate**: Ban rate.\n"
        "            - **win_rate**: Win rate.\n\n"
        "This endpoint is useful for:\n"
        "- Tracking hero performance trends over time.\n"
        "- Monitoring hero popularity and ban frequency.\n"
        "- Comparing win rates across different ranks and time periods."
    ),
    responses={
        200: {
            "description": "Successful Response",
            "content": {
                "application/json": {
                    "example": {
                        "code": 0,
                        "message": "OK",
                        "data": {
                            "records": [
                                {
                                    "_createdAt": 1719822297335,
                                    "_id": "668267db061f5179ffb909ac",
                                    "_updatedAt": 1774965307951,
                                    "data": {
                                        "bigrank": "101",
                                        "camp_type": "1",
                                        "main_heroid": 17,
                                        "match_type": "1",
                                        "win_rate": [
                                            {
                                                "app_rate": 0.00695,
                                                "ban_rate": 0.045781,
                                                "date": "2026-03-30",
                                                "win_rate": 0.439798
                                            }
                                        ]
                                    },
                                    "id": 158321,
                                    "sourceId": 1000030
                                }
                            ],
                            "total": 1
                        }
                    }
                }
            }
        }
    }
)
def hero_rate(
    hero_identifier: HeroIdentifier,
    rank: Rank = RankEnum.ALL,
    past_days: Annotated[
        Literal["7", "15", "30"],
        Query(
            alias="past-days",
            title="Rate Window",
            description="Rate window in days.",
        ),
    ] = "7",
    size: PageSize = 20,
    index: PageIndex = 1,
    lang: Lang = LanguageEnum.ENGLISH
) -> object:
    hero_id = require_hero_id(hero_identifier, lang)
    payload = build_query(size, index, filters=hero_stats_filters(hero_id, rank, match_type="1"), sorts=[])
    return fetch_hero_post(HERO_TRENDS_BY_DAYS[past_days], payload, lang)


@router.get(
    path="/heroes/{hero_identifier}/relations",
    name="api.heroes.hero_relation",
    response_model=HeroCollectionResponse,
    summary="Hero relations",
    description=(
        "Get information about the relations of a specific hero by ID or name. "
        "Supports query parameters for pagination and localization.\n\n"
        "Path parameters:\n"
        "- **hero_identifier**: Hero identifier as numeric hero ID or hero name. Accepts values like `30`, `Yi Sun-shin`, or `yisunshin`.\n\n"
        "Query parameters:\n"
        "- **size**: Number of items per page (minimum: 1).\n"
        "- **index**: Page index (starting from 1).\n"
        "- **lang**: Language code for localized content (default: `en`).\n\n"
        "The response includes hero relation data:\n"
        "- **records**: Array of hero entries, each containing:\n"
        "    - **data**:\n"
        "        - **hero**:\n"
        "            - **data**:\n"
        "                - **name**: Hero name.\n"
        "        - **hero_id**: Unique hero identifier.\n"
        "        - **relation**:\n"
        "            - **assist**:\n"
        "                - **target_hero_id**: Array of hero IDs that synergize well.\n"
        "            - **strong**:\n"
        "                - **target_hero_id**: Array of hero IDs that are countered.\n"
        "            - **weak**:\n"
        "                - **target_hero_id**: Array of hero IDs that counter this hero.\n\n"
        "This endpoint is useful for:\n"
        "- Understanding hero synergies (assist).\n"
        "- Identifying heroes that are countered (strong).\n"
        "- Recognizing heroes that counter the selected hero (weak).\n"
        "- Building balanced team compositions."
    ),
    responses={
        200: {
            "description": "Successful Response",
            "content": {
                "application/json": {
                    "example": {
                        "code": 0,
                        "message": "OK",
                        "data": {
                            "records": [
                                {
                                    "data": {
                                        "hero": {
                                            "data": {
                                                "name": "Miya"
                                            }
                                        },
                                        "hero_id": 1,
                                        "relation": {
                                            "assist": {
                                                "target_hero_id": [6, 70, 0]
                                            },
                                            "strong": {
                                                "target_hero_id": [3, 15, 27]
                                            },
                                            "weak": {
                                                "target_hero_id": [52, 101, 0]
                                            }
                                        }
                                    }
                                }
                            ],
                            "total": 1
                        }
                    }
                }
            }
        }
    }
)
def hero_relation(
    hero_identifier: HeroIdentifier,
    size: PageSize = 20,
    index: PageIndex = 1,
    lang: Lang = LanguageEnum.ENGLISH
) -> object:
    hero_id = require_hero_id(hero_identifier, lang)
    payload = build_query(size, index, filters=[eq("hero_id", hero_id)], sorts=[], fields=["hero.data.name"], object=[])
    return fetch_hero_post(HERO_LIST, payload, lang)


@router.get(
    path="/heroes/{hero_identifier}/counters",
    name="api.heroes.hero_counter",
    response_model=HeroCollectionResponse,
    summary="Hero counters",
    description=(
        "Get information about heroes that counter a specific hero by ID or name. "
        "Supports query parameters for rank tier, pagination, and localization.\n\n"
        "Path parameters:\n"
        "- **hero_identifier**: Hero identifier as numeric hero ID or hero name. Accepts values like `30`, `Yi Sun-shin`, or `yisunshin`.\n\n"
        "Query parameters:\n"
        "- days: Time window for counter data. Allowed values: `1`, `3`, `7`, `15`, `30`.\n"
        "- **rank**: Rank filter. Allowed values: `all`, `epic`, `legend`, `mythic`, `honor`, `glory`.\n"
        "- **size**: Number of items per page (minimum: 1).\n"
        "- **index**: Page index (starting from 1).\n"
        "- **lang**: Language code for localized content (default: `en`).\n\n"
        "The response includes hero counter data:\n"
        "- **records**: Array of hero entries, each containing:\n"
        "    - **data**:\n"
        "        - **main_hero**:\n"
        "            - **data**:\n"
        "                - **head**: Main hero portrait image URL.\n"
        "                - **name**: Main hero name.\n"
        "        - **main_heroid**: Main hero ID.\n"
        "        - **main_hero_channel**:\n"
        "            - **id**: Channel ID reference.\n"
        "        - **main_hero_appearance_rate**: Pick rate of the main hero.\n"
        "        - **main_hero_ban_rate**: Ban rate of the main hero.\n"
        "        - **main_hero_win_rate**: Win rate of the main hero.\n"
        "        - **sub_hero**: Array of counter heroes, each containing:\n"
        "            - **heroid**: Counter hero ID.\n"
        "            - **hero_win_rate**: Counter hero win rate.\n"
        "            - **hero_appearance_rate**: Counter hero pick rate.\n"
        "            - **increase_win_rate**: Impact of counter hero on win rate.\n"
        "            - **hero_channel**:\n"
        "                - **id**: Channel ID reference.\n"
        "            - **hero**:\n"
        "                - **data**:\n"
        "                    - **head**: Counter hero portrait image URL.\n"
        "            - **min_win_rate6** through **min_win_rate20**: Win rate breakdown across match durations.\n"
        "        - **sub_hero_last**: Array of negative synergy heroes, each containing:\n"
        "            - **heroid**: Sub-hero ID.\n"
        "            - **hero_win_rate**: Sub-hero win rate.\n"
        "            - **hero_appearance_rate**: Sub-hero pick rate.\n"
        "            - **increase_win_rate**: Negative impact on win rate.\n"
        "            - **min_win_rate6** through **min_win_rate20**: Win rate breakdown across match durations.\n\n"
        "This endpoint is useful for:\n"
        "- Identifying which heroes are effective counters.\n"
        "- Analyzing matchup dynamics.\n"
        "- Understanding performance trends across different ranks and match durations."
    ),
    responses={
        200: {
            "description": "Successful Response",
            "content": {
                "application/json": {
                    "example": {
                        "code": 0,
                        "message": "OK",
                        "data": {
                            "records": [
                                {
                                    "_createdAt": 1724837698334,
                                    "_id": "66ceef42af5771f18c500da2",
                                    "_updatedAt": 1774890906262,
                                    "data": {
                                        "bigrank": "9",
                                        "camp_type": "0",
                                        "main_hero": {
                                            "data": {
                                                "head": "https://akmweb.youngjoygame.com/web/svnres/img/mlbb/homepage/100_3391df36d6dcc54dd1c417098e15ec59.png",
                                                "name": "Fanny"
                                            }
                                        },
                                        "main_hero_appearance_rate": 0.009896,
                                        "main_hero_ban_rate": 0.073593,
                                        "main_hero_channel": {
                                            "id": 2678753
                                        },
                                        "main_hero_win_rate": 0.458363,
                                        "main_heroid": 17,
                                        "match_type": "0",
                                        "sub_hero": [
                                            {
                                                "hero": {
                                                    "data": {
                                                        "head": "https://akmweb.youngjoygame.com/web/svnres/img/mlbb/homepage/100_474cea36a4bfdc7bf7d94530853a99b2.png"
                                                    }
                                                },
                                                "hero_appearance_rate": 0.002274,
                                                "hero_channel": {
                                                    "id": 2678756
                                                },
                                                "hero_index": 1,
                                                "hero_win_rate": 0.553658,
                                                "heroid": 20,
                                                "increase_win_rate": 0.048121,
                                                "min_win_rate10_12": 0.452088,
                                                "min_win_rate12_14": 0.439306,
                                                "min_win_rate14_16": 0.426901,
                                                "min_win_rate16_18": 0.493865,
                                                "min_win_rate18_20": 0.465217,
                                                "min_win_rate20": 0.486553,
                                                "min_win_rate6": 0.333333,
                                                "min_win_rate6_8": 0.5,
                                                "min_win_rate8_10": 0.355263
                                            }
                                        ],
                                        "sub_hero_last": [
                                            {
                                                "hero": {
                                                    "data": {
                                                        "head": "https://akmweb.youngjoygame.com/web/svnres/img/mlbb/homepage/100_ff39deb9c6afec3d977fdbe9d86f78cb.png"
                                                    }
                                                },
                                                "hero_appearance_rate": 0.002147,
                                                "hero_channel": {
                                                    "id": 2678748
                                                },
                                                "hero_index": 1,
                                                "hero_win_rate": 0.476658,
                                                "heroid": 12,
                                                "increase_win_rate": -0.045228,
                                                "min_win_rate10_12": 0.384454,
                                                "min_win_rate12_14": 0.456767,
                                                "min_win_rate14_16": 0.435701,
                                                "min_win_rate16_18": 0.459155,
                                                "min_win_rate18_20": 0.420792,
                                                "min_win_rate20": 0.450402,
                                                "min_win_rate6": 1,
                                                "min_win_rate6_8": 0.315789,
                                                "min_win_rate8_10": 0.5
                                            }
                                        ]
                                    },
                                    "id": 103076,
                                    "sourceId": 1000027
                                }
                            ],
                            "total": 1
                        }
                    }
                }
            }
        }
    }
)
def hero_counter(
    hero_identifier: HeroIdentifier,
    days: StatsDays = "1",
    rank: Rank = RankEnum.ALL,
    size: PageSize = 20,
    index: PageIndex = 1,
    lang: Lang = LanguageEnum.ENGLISH
) -> object:
    hero_id = require_hero_id(hero_identifier, lang)
    payload = build_query(size, index, filters=_matchup_filters(hero_id, rank, match_type="0"), sorts=[])
    return fetch_hero_post(HERO_STATS_BY_DAYS[days], payload, lang)


@router.get(
    path="/heroes/{hero_identifier}/compatibility",
    name="api.heroes.hero_compatibility",
    response_model=HeroCollectionResponse,
    summary="Hero compatibility",
    description=(
        "Get compatibility information for a specific hero by ID or name. "
        "Supports query parameters for rank tier, pagination, and localization.\n\n"
        "Path parameters:\n"
        "- **hero_identifier**: Hero identifier as numeric hero ID or hero name. Accepts values like `30`, `Yi Sun-shin`, or `yisunshin`.\n\n"
        "Query parameters:\n"
        "- **days**: Time window for compatibility data. Allowed values: `1`, `3`, `7`, `15`, `30`.\n"
        "- **rank**: Rank filter. Allowed values: `all`, `epic`, `legend`, `mythic`, `honor`, `glory`.\n"
        "- **size**: Number of items per page (minimum: 1).\n"
        "- **index**: Page index (starting from 1).\n"
        "- **lang**: Language code for localized content (default: `en`).\n\n"
        "The response includes hero compatibility data:\n"
        "- **records**: Array of hero entries, each containing:\n"
        "    - **data**:\n"
        "        - **main_hero**:\n"
        "            - **data**:\n"
        "                - **head**: Main hero portrait image URL.\n"
        "                - **name**: Main hero name.\n"
        "        - **main_heroid**: Main hero ID.\n"
        "        - **main_hero_channel**:\n"
        "            - **id**: Channel ID reference.\n"
        "        - **main_hero_appearance_rate**: Pick rate of the main hero.\n"
        "        - **main_hero_ban_rate**: Ban rate of the main hero.\n"
        "        - **main_hero_win_rate**: Win rate of the main hero.\n"
        "        - **sub_hero**: Array of compatible heroes, each containing:\n"
        "            - **heroid**: Compatible hero ID.\n"
        "            - **hero_win_rate**: Compatible hero win rate.\n"
        "            - **hero_appearance_rate**: Compatible hero pick rate.\n"
        "            - **increase_win_rate**: Positive synergy impact on win rate.\n"
        "            - **hero_channel**:\n"
        "                - **id**: Channel ID reference.\n"
        "            - **hero**:\n"
        "                - **data**:\n"
        "                    - **head**: Compatible hero portrait image URL.\n"
        "            - **min_win_rate6** through **min_win_rate20**: Win rate breakdown across match durations.\n"
        "        - **sub_hero_last**: Array of negative synergy heroes, each containing:\n"
        "            - **heroid**: Sub-hero ID.\n"
        "            - **hero_win_rate**: Sub-hero win rate.\n"
        "            - **hero_appearance_rate**: Sub-hero pick rate.\n"
        "            - **increase_win_rate**: Negative impact on win rate.\n"
        "            - **min_win_rate6** through **min_win_rate20**: Win rate breakdown across match durations.\n\n"
        "This endpoint is useful for:\n"
        "- Identifying which heroes pair well with the selected hero.\n"
        "- Analyzing synergy and team composition effectiveness.\n"
        "- Recognizing combinations that reduce performance.\n"
        "- Understanding matchup dynamics across ranks and match durations."
    ),
    responses={
        200: {
            "description": "Successful Response",
            "content": {
                "application/json": {
                    "example": {
                        "code": 0,
                        "message": "OK",
                        "data": {
                            "records": [
                                {
                                    "_createdAt": 1724837698334,
                                    "_id": "66ceef42af5771f18c500d18",
                                    "_updatedAt": 1774890906262,
                                    "data": {
                                        "bigrank": "9",
                                        "camp_type": "1",
                                        "main_hero": {
                                            "data": {
                                                "head": "https://akmweb.youngjoygame.com/web/svnres/img/mlbb/homepage/100_3391df36d6dcc54dd1c417098e15ec59.png",
                                                "name": "Fanny"
                                            }
                                        },
                                        "main_hero_appearance_rate": 0.009896,
                                        "main_hero_ban_rate": 0.073593,
                                        "main_hero_channel": {
                                            "id": 2678753
                                        },
                                        "main_hero_win_rate": 0.458363,
                                        "main_heroid": 17,
                                        "match_type": "1",
                                        "sub_hero": [
                                            {
                                                "hero": {
                                                    "data": {
                                                        "head": "https://akmweb.youngjoygame.com/web/svnres/img/mlbb/homepage/100_6495be044c2d28106e200f6918391d54.png"
                                                    }
                                                },
                                                "hero_appearance_rate": 0.001064,
                                                "hero_channel": {
                                                    "id": 2678835
                                                },
                                                "hero_index": 1,
                                                "hero_win_rate": 0.487066,
                                                "heroid": 99,
                                                "increase_win_rate": 0.080441,
                                                "min_win_rate10_12": 0.536232,
                                                "min_win_rate12_14": 0.616162,
                                                "min_win_rate14_16": 0.483333,
                                                "min_win_rate16_18": 0.534247,
                                                "min_win_rate18_20": 0.469388,
                                                "min_win_rate20": 0.525424,
                                                "min_win_rate6": 0,
                                                "min_win_rate6_8": 0,
                                                "min_win_rate8_10": 0.363636
                                            }
                                        ],
                                        "sub_hero_last": [
                                            {
                                                "hero": {
                                                    "data": {
                                                        "head": "https://akmweb.youngjoygame.com/web/svnres/img/mlbb/homepage_1_9_47/100_d2d28d2fcb060726fa27553920ca1a33.png"
                                                    }
                                                },
                                                "hero_appearance_rate": 0.003218,
                                                "hero_channel": {
                                                    "id": 2678805
                                                },
                                                "hero_index": 1,
                                                "hero_win_rate": 0.447087,
                                                "heroid": 69,
                                                "increase_win_rate": -0.125309,
                                                "min_win_rate10_12": 0.096154,
                                                "min_win_rate12_14": 0.22973,
                                                "min_win_rate14_16": 0.25,
                                                "min_win_rate16_18": 0.342857,
                                                "min_win_rate18_20": 0.526316,
                                                "min_win_rate20": 0.531915,
                                                "min_win_rate6": 0,
                                                "min_win_rate6_8": 0,
                                                "min_win_rate8_10": 0.0625
                                            }
                                        ]
                                    },
                                    "id": 102938,
                                    "sourceId": 1000027
                                }
                            ],
                            "total": 1
                        }
                    }
                }
            }
        }
    }
)
def hero_compatibility(
    hero_identifier: HeroIdentifier,
    days: StatsDays = "1",
    rank: Rank = RankEnum.ALL,
    size: PageSize = 20,
    index: PageIndex = 1,
    lang: Lang = LanguageEnum.ENGLISH
) -> object:
    hero_id = require_hero_id(hero_identifier, lang)
    payload = build_query(size, index, filters=_matchup_filters(hero_id, rank, match_type="1"), sorts=[])
    return fetch_hero_post(HERO_STATS_BY_DAYS[days], payload, lang)
