from __future__ import annotations

from typing import Any

from app.core import config
from app.core.http import UpstreamHeaderBuilder, request_json
from app.core.security import BasePathProvider, UpstreamProvider
from app.core.upstream_cache import upstream_cache
from app.services.source import post_source
from app.utils.client_ip import get_bound_client_ip

# Names looked up in `UpstreamProvider`.
ACADEMY_POSTS = "academy_posts"  # form items: patch notes and community recommendations
ACADEMY_HEROES = "academy_heroes"
ACADEMY_ROLES = "academy_roles"
ACADEMY_EQUIPMENT = "academy_equipment"
ACADEMY_EQUIPMENT_EXPANDED = "academy_equipment_expanded"
ACADEMY_SPELLS = "academy_spells"
ACADEMY_EMBLEMS = "academy_emblems"
ACADEMY_RANKS = "academy_ranks"
ACADEMY_HERO_STATS = "academy_hero_stats"
ACADEMY_WIN_RATE_TIMELINE = "academy_win_rate_timeline"
ACADEMY_BUILDS = "academy_builds"
ACADEMY_MATCHUPS = "academy_matchups"  # counters (camp_type 0) and teammates (camp_type 1)
ACADEMY_TRENDS_BY_DAYS = {days: f"academy_trends_{days}d" for days in ("7", "15", "30")}

# Form and object numbers that scope ACADEMY_POSTS and hero catalog queries.
RECOMMENDED_FORM = "academy_recommended_form"
PATCH_NOTES_FORM = "academy_patch_notes_form"
POSTS_OBJECT = "academy_posts_object"
CATALOG_OBJECT = "academy_catalog_object"


def fetch_academy_post(source: str, payload: dict[str, Any], lang: str) -> Any:
    return post_source(BasePathProvider.get_base_path_academy(), UpstreamProvider.get(source), payload, lang)


def fetch_ratings(lang: str, subject: str | None = None) -> Any:
    """All hero ratings, or one rating subject when ``subject`` is given."""
    base_path = BasePathProvider.get_base_path_ratings()
    suffix = f"/{subject}" if subject is not None else "?offset=0"
    url = f"{config.require_access_key(config.RONE_DEV_ACCESS_KEY_V2, 'RONE_DEV_ACCESS_KEY_V2')}{base_path}{suffix}"

    def load() -> Any:
        headers = UpstreamHeaderBuilder.get_academy_header(lang, client_ip=get_bound_client_ip())
        return request_json(method="GET", url=url, headers=headers)

    return upstream_cache.get(("ratings", base_path, subject, lang), load)
