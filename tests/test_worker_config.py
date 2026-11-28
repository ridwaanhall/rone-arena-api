"""The Cloudflare Worker config must keep matching the repository layout."""

from __future__ import annotations

import json
import tomllib
from pathlib import Path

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
    # pywrangler resolves the Worker's packages from pyproject.toml, not uv.lock. Only httpx 0.28.1 has a Workers build
    # (it sends requests with fetch). 1.8.0 deployed the newly published 0.29.0 from PyPI instead, and every upstream
    # call ran out of CPU (error 1102) importing httpcore.
    project = tomllib.loads((_ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert [d for d in project["dependencies"] if d.startswith("httpx")] == ["httpx==0.28.1"]
