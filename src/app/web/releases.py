"""Releases shown on `/whats-new`, read from the project's GitHub Releases.

Each release body is written from `patch_notes.py` by the release workflow
(`.github/scripts/release_notes.py`): a summary line, then `### New`, `### Improved`,
`### Fixed` and `### Removed` lists, followed by GitHub's own list of pull requests.

The bundled notes are the fallback: they fill in releases whose body predates that shape,
and the whole page when GitHub is slow or rate-limiting, so the page is never empty.
"""
from __future__ import annotations

import logging
import re
import time
from typing import Any

from app.core.http import _get_client
from app.web.patch_notes import PATCH_NOTES, SECTIONS
from app.core.support import REPOSITORY_URL

RELEASES_API = "https://api.github.com/repos/ridwaanhall/rone-arena-api/releases?per_page=100"
FEED_URL = f"{REPOSITORY_URL}/releases.atom"

_KEEP_SECONDS = 3600
_RETRY_SECONDS = 300
_TIMEOUT_SECONDS = 4.0

_VERSION = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")
_HEADINGS = {heading.lower(): key for key, heading in SECTIONS}
_BY_AUTHOR = re.compile(r"\s+by @[\w\-\[\]]+ in (https://github\.com/\S+)$")

# (expires at, parsed GitHub releases by version). Kept after it expires, to serve when GitHub fails.
_cache: tuple[float, dict[str, dict[str, Any]]] | None = None


def parse_body(body: str) -> dict[str, Any]:
    """Split a release body into summary, categorised points and the developer list."""
    summary: list[str] = []
    items: list[tuple[str, str]] = []
    developers: list[dict[str, str]] = []
    compare = ""
    section: str | None = None
    seen_heading = False
    for raw in (body or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("#"):
            seen_heading = True
            title = line.lstrip("#").strip().lower()
            section = _HEADINGS.get(title) or ("developers" if title == "what's changed" else None)
            continue
        if line.startswith("**Full Changelog**"):
            found = re.search(r"https://github\.com/\S+", line)
            compare = found[0] if found else ""
            continue
        if line.startswith(("- ", "* ")):
            text = line[2:].strip()
            if section == "developers":
                url = ""
                author = _BY_AUTHOR.search(text)
                if author:
                    url = author[1]
                    text = text[: author.start()]
                developers.append({"text": text, "url": url})
            elif section:
                items.append((section, text))
            continue
        if not seen_heading:
            summary.append(line)
    return {"summary": " ".join(summary), "items": items, "developers": developers, "compare": compare}


def _parse_release(release: dict[str, Any]) -> tuple[str, dict[str, Any]] | None:
    version = str(release.get("tag_name") or "")
    if not _VERSION.match(version) or release.get("draft") or release.get("prerelease"):
        return None
    parsed = parse_body(str(release.get("body") or ""))
    parsed["date"] = str(release.get("published_at") or "")[:10]
    url = str(release.get("html_url") or "")
    parsed["url"] = url if url.startswith(REPOSITORY_URL) else ""
    return version, parsed


def fetch_github() -> list[dict[str, Any]]:
    """The raw release list, over the shared client (which imports httpx on first use)."""
    response = _get_client().get(
        RELEASES_API,
        headers={"Accept": "application/vnd.github+json", "User-Agent": "rone-arena-api"},
        timeout=_TIMEOUT_SECONDS,
    )
    response.raise_for_status()
    data = response.json()
    return data if isinstance(data, list) else []


def clear_cache() -> None:
    global _cache
    _cache = None


def _github_releases() -> dict[str, dict[str, Any]]:
    global _cache
    now = time.monotonic()
    if _cache and now < _cache[0]:
        return _cache[1]
    try:
        parsed = dict(filter(None, (_parse_release(release) for release in fetch_github() if isinstance(release, dict))))
        _cache = (now + _KEEP_SECONDS, parsed)
    except Exception as exc:  # any failure here must leave the page working
        logging.getLogger(__name__).warning("Could not read GitHub releases: %s", type(exc).__name__)
        _cache = (now + _RETRY_SECONDS, _cache[1] if _cache else {})
    return _cache[1]


def _bundled(entry: dict[str, Any]) -> dict[str, Any]:
    return {
        "version": str(entry["version"]),
        "date": str(entry["date"]),
        "summary": str(entry["summary"]),
        "items": [(key, point) for key, _ in SECTIONS for point in entry.get(key, [])],
        "developers": [],
        "compare": "",
        "url": f"{REPOSITORY_URL}/releases/tag/{entry['version']}",
    }


def _order(release: dict[str, Any]) -> tuple[int, ...]:
    return tuple(int(part) for part in release["version"].split("."))


def releases() -> list[dict[str, Any]]:
    """Every release, newest first. GitHub wins wherever it has the information."""
    merged = {str(entry["version"]): _bundled(entry) for entry in PATCH_NOTES}
    for version, found in _github_releases().items():
        known = merged.get(version)
        if known is None:
            # Releases older than the bundled history only show if written in the same shape.
            if not found["items"]:
                continue
            known = merged[version] = {"version": version, "items": [], "summary": "", "date": "", "url": ""}
        for key in ("date", "url", "developers", "compare"):
            known[key] = found[key] or known.get(key, [] if key == "developers" else "")
        if found["items"]:
            known["items"] = found["items"]
            known["summary"] = found["summary"] or known["summary"]
    return sorted(merged.values(), key=_order, reverse=True)
