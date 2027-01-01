from __future__ import annotations

import re
import subprocess
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from fastapi.testclient import TestClient

from app.core.security import ADDRESS_KEY, BasePathProvider, BaseUserPathProvider, UpstreamProvider
from app.main import app

pytestmark = pytest.mark.real_key

client = TestClient(app)
ROOT = Path(__file__).resolve().parents[1]
BINARY = {".png", ".jpg", ".webp", ".ico", ".woff2", ".lock"}


def _pattern() -> re.Pattern[str]:
    values = {UpstreamProvider.get(name) for name in UpstreamProvider.TOKENS}
    private = {
        ADDRESS_KEY,
        BasePathProvider.get_base_path(),
        BasePathProvider.get_base_path_academy(),
        BasePathProvider.get_base_path_ratings(),
        BaseUserPathProvider.get_base_url_path_auth(),
        BaseUserPathProvider.get_base_url_path_data(),
        BaseUserPathProvider.get_base_url_path_stats(),
    }
    private.update(host for value in values | private if value.startswith("https://") and (host := urlsplit(value).hostname))
    addresses = "|".join(map(re.escape, private))
    routes = "|".join(map(re.escape, values))
    return re.compile(rf"{addresses}|(?<!\w)(?:{routes})(?!\w)", re.IGNORECASE)


def test_stored_values_are_not_repeated_in_the_repository() -> None:
    pattern = _pattern()
    listing = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split("\n")
    paths = [ROOT / name for name in listing if name and (ROOT / name).is_file() and (ROOT / name).suffix not in BINARY]

    assert not [str(path) for path in paths if pattern.search(path.read_text(encoding="utf-8", errors="ignore"))]


@pytest.mark.parametrize("url", ["/api/openapi.json", "/api", "/llms.txt", "/llms-full.txt", "/docs/heroes", "/docs/academy", "/docs/user", "/docs/addon", "/docs/news", "/docs/media", "/docs/lore", "/guides/sign-in", "/search-index.json"])
def test_stored_values_are_not_repeated_in_the_documentation(url: str) -> None:
    response = client.get(url)

    assert response.status_code == 200
    # Report only the public route, never the secret that appeared in the response.
    if _pattern().search(response.text):
        pytest.fail(f"Private upstream value found on {url}")
