"""What the first request of a fresh Worker copy must not load.

A Worker copy has about 2 s of CPU for all it does. Until Dec 2026 its first request spent about 0.6 s of that compiling
httpx, cryptography and anyio's asyncio backend, and copies died with error 1102 (`core/http.py`).
"""
from __future__ import annotations

import inspect
import subprocess
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.padding import PKCS7
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from app.core import security
from app.core.security import CryptoManager
from app.main import app


def _web_crypto(monkeypatch) -> None:
    """Pretend to run in Pyodide: a JavaScript ``crypto.subtle`` that really decrypts."""

    def import_key(kind, key, name, extractable, usages):
        assert (kind, name, extractable, usages) == ("raw", "AES-CBC", False, ["decrypt"])
        return key

    def decrypt(options, key, text):
        assert options["name"] == "AES-CBC"
        decryptor = Cipher(algorithms.AES(key), modes.CBC(options["iv"])).decryptor()
        unpadder = PKCS7(128).unpadder()
        plain = unpadder.update(decryptor.update(text) + decryptor.finalize()) + unpadder.finalize()
        return SimpleNamespace(to_bytes=lambda: plain)

    js = ModuleType("js")
    js.crypto = SimpleNamespace(subtle=SimpleNamespace(importKey=import_key, decrypt=decrypt))
    js.Object = SimpleNamespace(fromEntries=lambda entries: entries)
    ffi = ModuleType("pyodide.ffi")
    ffi.run_sync = lambda value: value
    ffi.to_js = lambda value, dict_converter=None: value
    monkeypatch.setitem(sys.modules, "js", js)
    monkeypatch.setitem(sys.modules, "pyodide", ModuleType("pyodide"))
    monkeypatch.setitem(sys.modules, "pyodide.ffi", ffi)


@pytest.mark.parametrize("text", ["", "1234567", "https://upstream.test/sixteen-bytes-and-more"])
def test_the_worker_reads_the_same_tokens_with_web_crypto(monkeypatch, text) -> None:
    token = CryptoManager("test-secret").encrypt(text)
    _web_crypto(monkeypatch)
    monkeypatch.setattr(security, "CryptoManager", lambda key: pytest.fail("cryptography must not be loaded"))

    assert security._worker_decrypt("test-secret", token) == text


def test_the_worker_refuses_a_token_made_with_another_key(monkeypatch) -> None:
    token = CryptoManager("another-secret").encrypt("https://upstream.test")
    _web_crypto(monkeypatch)

    with pytest.raises(ValueError, match="not made with this key"):
        security._worker_decrypt("test-secret", token)


def test_no_route_depends_on_a_generator() -> None:
    """FastAPI runs a ``yield`` dependency in an anyio cancel scope, which loads anyio's asyncio backend."""

    def generators(dependant) -> list[str]:
        own = [dependant.call.__name__] if inspect.isasyncgenfunction(dependant.call) or inspect.isgeneratorfunction(dependant.call) else []
        return own + [name for child in dependant.dependencies for name in generators(child)]

    routes = [route for route in _api_routes(app) if generators(route.dependant)]
    assert [(route.path, generators(route.dependant)) for route in routes] == []


def _api_routes(owner) -> list[APIRoute]:
    found = []
    for route in owner.routes:
        if isinstance(route, APIRoute):
            found.append(route)
        elif router := getattr(route, "original_router", None) or getattr(route, "router", None):
            found += _api_routes(router)
    return found


def test_api_routes_are_found() -> None:
    # Guards the test above against a FastAPI release that nests its routes in another way.
    assert {"hero_counter", "hero_rank", "hero_list"} <= {route.endpoint.__name__ for route in _api_routes(app)}


def test_startup_does_not_load_them_either() -> None:
    """They would not fit in the Worker's startup snapshot (error 10021)."""
    code = "import sys, app.main; print([name for name in ('httpx', 'cryptography', 'bs4') if name in sys.modules])"
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True, cwd=Path(__file__).parent.parent / "src")
    assert result.stdout.strip() == "[]"


def test_a_caller_s_address_does_not_reach_the_next_request(monkeypatch) -> None:
    sent: list[str | None] = []

    def fake_request_json(*, headers, **_):
        sent.append(headers.get("X-Forwarded-For"))
        return {"code": 0, "data": {"records": []}}

    monkeypatch.setattr("app.services.source.request_json", fake_request_json)
    with TestClient(app) as client:
        client.get("/api/heroes?size=1", headers={"x-forwarded-for": "36.80.5.9"})
        client.get("/api/heroes?size=2")

    assert sent == ["36.80.5.9", None]
