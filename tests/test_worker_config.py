"""The Cloudflare Worker config must keep matching the repository layout."""

from __future__ import annotations

import json
import tomllib
from pathlib import Path

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

_ROOT = Path(__file__).resolve().parents[1]


def _wrangler() -> dict:
    return json.loads((_ROOT / "wrangler.jsonc").read_text(encoding="utf-8"))


def test_worker_entry_point_and_assets_exist() -> None:
    config = _wrangler()
    assert (_ROOT / config["main"]).is_file()
    assets = _ROOT / config["assets"]["directory"]
    assert (assets / "static" / "css" / "arena.css").is_file()
    assert (assets / "images" / "guides").is_dir()


def test_worker_requires_the_secrets_the_app_reads() -> None:
    config_source = (_ROOT / "src" / "app" / "core" / "config.py").read_text(encoding="utf-8")
    required = set(_wrangler()["secrets"]["required"])
    assert required == {"SECRET_KEY", "RONE_DEV_ACCESS_KEY", "RONE_DEV_ACCESS_KEY_V2"}
    for name in required:
        # The two access keys have a default so previews start; the Worker still requires all three.
        assert f'env_str("{name}"' in config_source


def test_worker_vars_keep_the_service_fully_available() -> None:
    variables = _wrangler()["vars"]
    assert variables["IS_MAINTENANCE"] == "false"
    assert variables["IS_HIGH_TRAFFIC"] == "false"
    assert variables["DEBUG"] == "false"


def test_httpx_is_pinned_to_the_build_the_worker_can_run() -> None:
    # pywrangler resolves the Worker's packages from pyproject.toml (with pylock.toml as its pins), not uv.lock. Only httpx 0.28.1 has a Workers build
    # (it sends requests with fetch). 1.8.0 deployed the newly published 0.29.0 from PyPI instead, and every upstream
    # call ran out of CPU (error 1102) importing httpcore.
    project = tomllib.loads((_ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert [d for d in project["dependencies"] if d.startswith("httpx")] == ["httpx==0.28.1"]


def _worker_lock() -> dict[str, dict]:
    # pylock.toml is what pywrangler writes and then reuses: pins already in it are kept on the next sync, so a deploy
    # takes the committed versions instead of the newest ones.
    lock = tomllib.loads((_ROOT / "pylock.toml").read_text(encoding="utf-8"))
    return {canonicalize_name(package["name"]): package for package in lock["packages"]}


def test_worker_lockfile_covers_every_worker_dependency() -> None:
    # A floor raised or a package added without a new sync would let the deploy pick that version by itself.
    project = tomllib.loads((_ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    locked = _worker_lock()
    required = [Requirement(text) for text in project["dependencies"]]
    required = [r for r in required if r.marker is None or r.marker.evaluate({"sys_platform": "emscripten"})]
    assert required
    for requirement in [*required, Requirement("workers-runtime-sdk")]:
        package = locked.get(canonicalize_name(requirement.name))
        assert package, f"{requirement.name} is not in pylock.toml"
        assert requirement.specifier.contains(package["version"]), f"{requirement} does not allow {package['version']}"


def test_worker_lockfile_offers_the_workers_build_of_httpx() -> None:
    httpx = _worker_lock()["httpx"]
    assert httpx["version"] == "0.28.1"
    assert any("/pyodide/" in wheel["url"] for wheel in httpx["wheels"])


def test_the_worker_has_the_bucket_the_answer_store_reads() -> None:
    from app.core.answer_store import BINDING

    assert [bucket["binding"] for bucket in _wrangler()["r2_buckets"]] == [BINDING]
