"""Draw every page of the website once and save it as a plain file, for the public Worker to serve.

    uv run python scripts/build_site.py            # writes edge/site/

A page only changes with a release, so nothing has to run when a visitor opens it. Cloudflare serves the files in
`edge/site/` without running the Worker, and such requests are free and not counted in the account's 100,000 a day.

No key and no network are needed: pages never open an encrypted address.
"""
from __future__ import annotations

import base64
import hashlib
import os
import re
import shutil
import sys
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "edge" / "site"
# What a page says must not depend on the computer that builds it (a local .env sets DEBUG).
os.environ |= {"DEBUG": "false", "IS_MAINTENANCE": "false", "IS_HIGH_TRAFFIC": "false", "BASE_URL": "https://arena.rone.dev/"}
# The settings ask for a key, but no page may need the real one: with this, a page that tried would fail the build.
os.environ["ADDRESS_KEY"] = "not-needed-to-draw-pages"
sys.path.insert(0, str(ROOT / "src"))

from fastapi.testclient import TestClient  # noqa: E402

from app.core.config import BASE_URL  # noqa: E402
from app.main import app  # noqa: E402
from app.web.routers.root import markdown_path  # noqa: E402

ADDRESS = BASE_URL.rstrip("/")
# Next to the pages of the sitemap and their markdown twins.
OTHER = ("/sitemap.xml", "/llms.txt", "/llms-full.txt", "/search-index.json", "/permissions.json")
# The Worker sends these itself (`edge/src/pages.js`), since they share /api/ with the data.
API = {
    "/api": "api/index.json", "/api/buckme": "api/buckme.json", "/api/openapi.json": "api/openapi.json",
    "/api/docs": "api/docs.html", "/api/redoc": "api/redoc.html",
}
# The API reference pages load these from a public file server. One exact version with its fingerprint: a changed file does not run,
# since a script on our address could read a signed-in player's token. The fingerprints are of the files in the npm packages.
OUTSIDE = {
    "swagger-ui-dist@5/swagger-ui.css": ("swagger-ui-dist@5.36.0/swagger-ui.css", "z/AtSaOHGn5MJ5auAHXUypohywlIWLBZo1jeGmhdpVIbCnFhxAH92cwdV41oyINc"),
    "swagger-ui-dist@5/swagger-ui-bundle.js": ("swagger-ui-dist@5.36.0/swagger-ui-bundle.js", "fUpRgC19yPykTqzdrUbdAg8NTiu16NEKf9U12J+IJWCg8/1mEI8f2+PEIz60Wyd+"),
    "redoc@2/bundles/redoc.standalone.js": ("redoc@2.5.4/bundles/redoc.standalone.js", "w447zOpYfw/1Tv/5AK9NfHTlQIqE3RVR6KY62jCyy9zNDgO64cMwGGP1Fj0zJVf5"),
}
OUTSIDE_AT = "https://cdn.jsdelivr.net/npm/"
HEADERS = f"""
# Written by scripts/build_site.py.
/*.md
  Content-Type: text/markdown; charset=utf-8
  Link: <{ADDRESS}/:splat>; rel="canonical"

/*.txt
  Content-Type: text/plain; charset=utf-8

/search-index.json
  Cache-Control: public, max-age=300
"""
# `src/app/web/routers/redirects.py`, for addresses that no file answers (a test keeps the two equal).
REDIRECTS = """
/support /buckme 301
/support.md /buckme.md 301
/guides/choose-a-host /guides/first-request 301
/guides/choose-a-host.md /guides/first-request.md 301
/web /docs 301
/web.md /docs.md 301
/tools/standings /esports/simulator 301
/tools/standings.md /esports/simulator.md 301
/patch-notes /whats-new 301
/patch-notes.md /whats-new.md 301
/blog /guides 301
/blog.md /guides.md 301
/blog/rone-arena-1-1-0-release-notes /whats-new 301
/blog/mlbb-api-web-v4-0-7-release-notes-4-0-6-to-4-0-8 /whats-new 301
/blog/mlbb-api-web-v4-0-4-release-notes-3-2-3-4-0-4 /whats-new 301
/blog/mlbb-api-web-v3-2-3-changelog-3-2-2-3-2-3 /whats-new 301
/blog/mlbb-api-web-v3-2-2-changelog-v3-2-1-v3-2-2 /whats-new 301
/web/* /docs/:splat 301
/blog/* /guides 301
"""


def pin(text: str) -> str:
    """The page with its outside files pinned to one version and fingerprint."""
    for loose, (exact, fingerprint) in OUTSIDE.items():
        text = text.replace(f'"{OUTSIDE_AT}{loose}"', f'"{OUTSIDE_AT}{exact}" integrity="sha384-{fingerprint}" crossorigin="anonymous"')
    return text


class _Scripts(HTMLParser):
    """Collects the text of the scripts written in a page. Read as HTML, since a pattern misses what a browser still runs."""

    def __init__(self) -> None:
        super().__init__()
        self.found: list[str] = []
        self.inside = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        about = dict(attrs)
        self.inside = tag == "script" and "src" not in about and "json" not in (about.get("type") or "")
        if self.inside:
            self.found.append("")

    def handle_endtag(self, tag: str) -> None:
        self.inside = False

    def handle_data(self, data: str) -> None:
        if self.inside:
            self.found[-1] += data


def inline_scripts(text: str) -> list[str]:
    """The scripts that run from the page itself: not a file's, and not data for search engines."""
    reader = _Scripts()
    reader.feed(text)
    reader.close()
    return [script for script in reader.found if script]


def policy(target: Path) -> str:
    """The security headers of every page: only our own scripts run, and no other site can show a page in a frame."""

    def csp(files: list[Path], scripts: str, styles: str = "", more: str = "") -> str:
        inline = {script for file in files for script in inline_scripts(file.read_text())}
        hashes = sorted(f"'sha256-{base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()}'" for script in inline)
        return (
            f"  Content-Security-Policy: default-src 'none'; script-src 'self' {' '.join(hashes)} {scripts}; "
            f"style-src 'self' 'unsafe-inline' https://fonts.googleapis.com {styles}; font-src 'self' https://fonts.gstatic.com; "
            f"img-src 'self' data: https:; media-src https:; manifest-src 'self'; "
            f"connect-src 'self' {ADDRESS} https://api.github.com https://*.google-analytics.com https://*.analytics.google.com https://*.googletagmanager.com; "
            f"form-action 'self'; base-uri 'none'; frame-ancestors 'none'{more}"
        )

    reference = {"/api/docs": target / "api/docs.html", "/api/redoc": target / "api/redoc.html"}
    every = [file for file in target.rglob("*.html") if file not in reference.values()]
    rules = ["", "/*", csp(every, "https://www.googletagmanager.com"), "  X-Frame-Options: DENY", "  Referrer-Policy: strict-origin-when-cross-origin"]
    rules.append("  Permissions-Policy: camera=(), geolocation=(), microphone=(), payment=(), usb=()")
    for path, file in reference.items():
        used = re.findall(rf'"({re.escape(OUTSIDE_AT)}[^"]+)"', file.read_text())
        scripts, styles = (" ".join(url for url in used if url.endswith(end)) for end in (".js", ".css"))
        rules += ["", path, "  ! Content-Security-Policy", csp([file], scripts, styles, "; worker-src blob:")]
    return "\n".join([*rules, ""])


def pages(client: TestClient) -> dict[str, str]:
    """Every address of the website, and the file that answers it."""
    listed = [loc.removeprefix(ADDRESS) or "/" for loc in re.findall(r"<loc>([^<]+)</loc>", client.get("/sitemap.xml").text)]
    listed.append("/esports")  # The same page as /esports/id, so the sitemap leaves it out.
    files = {path: "index.html" if path == "/" else f"{path[1:]}.html" for path in listed}
    files |= {twin: twin[1:] for twin in map(markdown_path, listed)}
    return files | {path: path[1:] for path in OTHER} | API


def build(target: Path = SITE) -> int:
    client = TestClient(app, base_url=ADDRESS)
    shutil.rmtree(target, ignore_errors=True)
    shutil.copytree(ROOT / "public", target)
    files = pages(client)
    for path, name in files.items():
        response = client.get(path, follow_redirects=False)
        if response.status_code != 200:
            raise SystemExit(f"{path} answered {response.status_code}")
        file = target / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(pin(response.text).encode() if name.startswith("api/") and name.endswith(".html") else response.content)
    with (target / "_headers").open("a") as headers:
        headers.write(HEADERS + policy(target))
    (target / "_redirects").write_text(REDIRECTS.lstrip())
    return len(files)


if __name__ == "__main__":
    print(f"{build()} pages written to {SITE.relative_to(ROOT)}/")
