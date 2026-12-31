from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import ADDRESS_KEY
from app.core.security import UpstreamProvider
from app.main import app

pytestmark = pytest.mark.skipif(not ADDRESS_KEY, reason="needs the real ADDRESS_KEY to decrypt the stored tokens")

client = TestClient(app)
ROOT = Path(__file__).resolve().parents[1]
BINARY = {".png", ".jpg", ".webp", ".ico", ".woff2", ".lock"}


def _pattern() -> re.Pattern[str]:
    values = sorted((UpstreamProvider.get(name) for name in UpstreamProvider.TOKENS), key=len, reverse=True)
    return re.compile(r"(?<!\w)(?:%s)(?!\w)" % "|".join(map(re.escape, values)))


def test_stored_values_are_not_repeated_in_the_repository() -> None:
    pattern = _pattern()
    listing = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split("\n")
    paths = [ROOT / name for name in listing if name and (ROOT / name).is_file() and (ROOT / name).suffix not in BINARY]

    assert not [str(path) for path in paths if pattern.search(path.read_text(encoding="utf-8", errors="ignore"))]


@pytest.mark.parametrize("url", ["/api/openapi.json", "/api", "/llms.txt", "/llms-full.txt", "/docs/heroes", "/docs/academy", "/docs/user", "/docs/addon", "/docs/news", "/docs/media", "/docs/lore", "/guides/sign-in", "/search-index.json"])
def test_stored_values_are_not_repeated_in_the_documentation(url: str) -> None:
    response = client.get(url)

    assert response.status_code == 200
    assert not [match.group() for match in _pattern().finditer(response.text)]
