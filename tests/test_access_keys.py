from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core import security
from app.main import app

client = TestClient(app)
SRC = Path(__file__).parent.parent / "src"


def test_address_key_is_required() -> None:
    env = {key: value for key, value in os.environ.items() if key != "ADDRESS_KEY"}
    code = "import dotenv; dotenv.load_dotenv = lambda *a, **k: False\nimport sys; sys.path.insert(0, %r)\nfrom app import main" % str(SRC)
    done = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True)

    assert done.returncode != 0
    assert "ADDRESS_KEY" in done.stderr


@pytest.mark.parametrize("path", ["/api/heroes/rank", "/api/academy/roles", "/api/academy/heroes/ratings", "/api/news", "/api/esports/kh/standings"])
def test_a_wrong_key_answers_503_and_calls_nobody(monkeypatch, path: str) -> None:
    security._decrypt.cache_clear()
    monkeypatch.setattr(security, "ADDRESS_KEY", "another-key")
    try:
        response = client.get(path)
    finally:
        security._decrypt.cache_clear()

    assert response.status_code == 503
    assert response.json()["code"] == "NOT_CONFIGURED"
    assert "ADDRESS_KEY" in response.text and "another-key" not in response.text
