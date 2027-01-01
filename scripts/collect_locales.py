"""Export public localized game lists and per-hero records for Wrangler bulk upload.

Run sequentially from a configured checkout. The edge never sends visitor data to this job.
"""
import argparse
import json
import time
from collections import defaultdict
from pathlib import Path
from urllib.parse import quote

from fastapi.testclient import TestClient

from app.api.routers import heroes
from app.core.enums import LanguageEnum
from app.reader import PublicGameResponse, app

LISTS = (
    "heroes/rank", "heroes", "heroes/positions", "academy/heroes", "academy/heroes/catalog",
    "academy/equipment", "academy/equipment/expanded", "academy/emblems", "academy/roles",
    "academy/spells", "academy/ranks", "academy/meta/version",
)


def validate(answer):
    data = answer["data"]
    if answer.get("code") != 0 or not data["records"] or len(data["records"]) != data["total"]:
        raise ValueError("Incomplete public collection")
    answer["_roneFetchedAt"] = int(time.time() * 1000)
    return data["records"]


def localized_heroes(lang):
    """Use the same public projections as the detail and skill-combo routes, grouped in bounded shards."""
    shards = defaultdict(dict)
    roster = set()
    for suffix, source, objects in (
        ("", heroes.HERO_LIST, []),
        ("/skill-combos", heroes.HERO_SKILL_COMBOS, [heroes.UpstreamProvider.get_int(heroes.SKILL_COMBOS_OBJECT)]),
    ):
        time.sleep(4)
        query = heroes.build_query(500, 1, filters=[], sorts=[], object=objects)
        raw = heroes.fetch_hero_post(source, query, lang)
        answer = heroes.HeroCollectionResponse.model_validate(raw).model_dump(mode="json", by_alias=True)
        by_id = defaultdict(list)
        for row in validate(answer):
            hero_id = int(row["data"]["hero_id"])
            by_id[hero_id].append(row)
        if not suffix:
            roster = set(by_id)
        if set(by_id) != roster:
            raise ValueError("Hero coverage differs between collections")
        for hero_id, records in by_id.items():
            path = f"/api/heroes/{hero_id}{suffix}" + (f"?lang={lang.value}" if lang.value != "en" else "")
            shards[hero_id // 16][path] = {
                **answer, "data": {**answer["data"], "total": len(records), "records": records},
            }
    for shard, answers in shards.items():
        yield f"v1/localized/{lang.value}/{shard}", answers


def collect(mode, languages, dest):
    dest.mkdir(parents=True, exist_ok=True)
    manifest = []
    file = dest / "manifest.json"
    file.unlink(missing_ok=True)

    def save(key, answer):
        target = dest / f"{len(manifest)}.json"
        target.write_bytes(PublicGameResponse(answer).body)
        manifest.append({"key": quote(key, safe="/"), "file": str(target.resolve())})

    with TestClient(app) as client:
        for lang in languages:
            if mode == "details":
                for key, answer in localized_heroes(lang):
                    save(key, answer)
            else:
                for route in LISTS:
                    time.sleep(4)
                    path = "/api/" + route
                    response = client.get(path, params={"lang": lang.value, "size": 500})
                    response.raise_for_status()
                    answer = response.json()
                    validate(answer)
                    save("v1/full" + path + (f"?lang={lang.value}" if lang.value != "en" else ""), answer)
            file.write_text(json.dumps(manifest), encoding="utf8")
            print(lang.value, len(manifest), "verified snapshots", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("lists", "details"))
    parser.add_argument("--lang", nargs="+", choices=[lang.value for lang in LanguageEnum])
    args = parser.parse_args()
    locales = [LanguageEnum(value) for value in args.lang] if args.lang else list(LanguageEnum)
    try:
        collect(args.mode, locales, Path(".wrangler/locales") / args.mode)
    except Exception as error:
        raise SystemExit(f"Collection stopped ({type(error).__name__}). Only completed locales were staged.") from None
