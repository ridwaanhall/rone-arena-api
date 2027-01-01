"""Prepare a Wrangler bulk manifest from one sequential read of the public patch articles."""
import json
import time
from pathlib import Path

from app.reader import PublicGameResponse
from app.services.heroes import get_hero_index
from app.services.patches import SOURCE_LANG, _parsed, hero_history, list_patches

DEST = Path(".wrangler/patches")


def export(ids, posts, articles, dest=DEST):
    if not ids or not posts or not any(article["heroes"] for article in articles.values()):
        raise ValueError("Refusing to replace the patch archive with an empty collection")
    dest.mkdir(parents=True, exist_ok=True)
    manifest = []
    for hero_id in sorted(ids):
        answer = hero_history(hero_id, posts, articles)
        file = dest / f"hero-{hero_id}.json"
        file.write_bytes(PublicGameResponse(answer).body)
        manifest.append({"key": f"v1/api/heroes/{hero_id}/patches", "file": str(file.resolve())})
    (dest / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    print(f"Prepared {len(manifest)} hero histories from {len(posts)} articles.")


def main():
    DEST.mkdir(parents=True, exist_ok=True)
    (DEST / "manifest.json").unlink(missing_ok=True)
    posts = list_patches(SOURCE_LANG)
    time.sleep(4)
    index = get_hero_index(SOURCE_LANG)
    articles = {}
    for post in posts:
        time.sleep(4)
        post_id = int(post["post_id"])
        articles[post_id] = _parsed(post_id)
    export(set(index.ids_by_name.values()), posts, articles)


if __name__ == "__main__":
    main()
