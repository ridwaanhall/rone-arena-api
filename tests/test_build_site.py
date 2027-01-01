from __future__ import annotations

import importlib.util
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.web.routers.redirects import router as redirects

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("build_site", ROOT / "scripts" / "build_site.py")
assert _spec and _spec.loader
client = TestClient(app)


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    import os

    before = dict(os.environ)
    module = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(module)
    # On Windows, resetting an empty environment value deletes it (including Git configuration).
    for name in os.environ.keys() - before.keys():
        del os.environ[name]
    os.environ.update({name: value for name, value in before.items() if os.environ.get(name) != value})
    target = tmp_path_factory.mktemp("site") / "site"
    module.build(target)
    return module, target


def test_every_page_and_its_markdown_twin_is_a_file(built) -> None:
    module, target = built
    for name in module.pages(client).values():
        assert (target / name).stat().st_size > 0, name
    for name in ("index.html", "docs/heroes.html", "docs/heroes.md", "api/openapi.json", "static/css/arena.css", "favicon.ico"):
        assert (target / name).is_file(), name


def test_the_files_stay_inside_cloudflares_free_limits(built) -> None:
    _, target = built
    files = [path for path in target.rglob("*") if path.is_file()]
    assert len(files) < 20_000
    assert max(path.stat().st_size for path in files) < 25 * 1024 * 1024


def test_links_between_pages_lead_to_a_file_or_a_redirect(built) -> None:
    module, target = built
    known = set(module.pages(client)) | {line.split()[0] for line in module.REDIRECTS.strip().splitlines()}
    missing = set()
    for page in target.rglob("*.html"):
        for link in re.findall(r'href="(/[^"#?]*)', page.read_text()):
            if link not in known and not link.startswith(("/web/", "/blog/")) and not (target / link[1:]).is_file():
                missing.add(link)
    assert not missing


def test_old_addresses_redirect_as_they_do_in_the_app(built) -> None:
    module, _ = built
    lines = [line.split() for line in module.REDIRECTS.strip().splitlines()]
    for source, target, status in lines:
        response = client.get(source.replace("*", "heroes"), follow_redirects=False)
        assert (response.headers["location"], response.status_code) == (target.replace(":splat", "heroes"), int(status)), source
    sources = {source for source, _, _ in lines}
    for route in redirects.routes:
        if "{" not in route.path and not route.path.startswith("/api/"):
            assert route.path in sources, route.path


def test_the_site_is_drawn_without_the_secret_key(tmp_path) -> None:
    """Cloudflare builds the website, and the key is not there."""
    import os
    import subprocess
    import sys

    env = {k: v for k, v in os.environ.items() if k != "ADDRESS_KEY"} | {"PYTHONPATH": str(ROOT / "src")}
    code = f"import runpy; runpy.run_path({str(ROOT / 'scripts' / 'build_site.py')!r}); import app.core.config as c; print(c.ADDRESS_KEY)"
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True, cwd=tmp_path, env=env)
    assert result.stdout.strip() == "not-needed-to-draw-pages"


def _policies(target: Path) -> dict[str, str]:
    """The security policy of each rule in `_headers`."""
    rules: dict[str, str] = {}
    for line in (target / "_headers").read_text().splitlines():
        if line.startswith("/"):
            rule = line.strip()
        elif line.strip().startswith("Content-Security-Policy:"):
            rules[rule] = line.split(":", 1)[1]
    return rules


def test_a_page_runs_only_our_own_scripts_and_no_site_can_frame_it(built) -> None:
    import base64
    import hashlib

    module, target = built
    policies = _policies(target)
    assert set(policies) == {"/*", "/api/docs", "/api/redoc"}
    for policy in policies.values():
        scripts = re.search(r"script-src ([^;]+)", policy)
        assert scripts and "unsafe" not in scripts[1] and "https: " not in scripts[1]
        assert not re.search(r"https://cdn[^ ;]*/npm/?[ ;]", policy)
        assert "frame-ancestors 'none'" in policy and "base-uri 'none'" in policy
    for page in target.rglob("*.html"):
        name = f"/{page.relative_to(target).with_suffix('').as_posix()}"
        policy = policies.get(name, policies["/*"])
        text = page.read_text()
        for script in module.inline_scripts(text):
            assert base64.b64encode(hashlib.sha256(script.encode()).digest()).decode() in policy, name
        assert not re.search(r"<[^>]+\son[a-z]+=", text), name


def test_scripts_are_found_the_way_a_browser_finds_them(built) -> None:
    module, _ = built
    page = """<script>a < b && c()</script><SCRIPT type="module">two()</SCRIPT ><script>three()</script\t\n bar>
    <script src="/x.js"></script><script type="application/ld+json">{"no": 1}</script><p>four()</p><script></script>"""
    assert module.inline_scripts(page) == ["a < b && c()", "two()", "three()"]


def test_scripts_from_other_sites_are_one_exact_file(built) -> None:
    _, target = built
    for page in target.rglob("*.html"):
        for tag in re.findall(r'<(?:script|link)[^>]+https://cdn[^>]+>', page.read_text()):
            assert re.search(r"@\d+\.\d+\.\d+/", tag) and 'integrity="sha384-' in tag and "crossorigin" in tag, (page.name, tag)


def test_headers_stay_inside_cloudflares_limit(built) -> None:
    _, target = built
    assert max(len(line) for line in (target / "_headers").read_text().splitlines()) < 2000


def test_every_address_our_scripts_call_is_allowed(built) -> None:
    """The browser blocks any other, with only a line in its console."""
    _, target = built
    policy = _policies(target)["/*"]
    for file in (target / "static/js").glob("*.js"):
        for host in re.findall(r'(?:fetch\(|\.src = )"(https://[^/"]+)', file.read_text()):
            assert host in policy, (file.name, host)
