"""This repository is public: no key, token or private address may be written in it."""
from __future__ import annotations

import importlib.util
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
BINARY = {".png", ".jpg", ".webp", ".ico", ".woff2", ".lock"}
SECRETS = re.compile(
    r"gh[pousr]_[A-Za-z0-9]{20,}|github_pat_\w{20,}|sk-[A-Za-z0-9_-]{20,}|AKIA[0-9A-Z]{16}|AIza[\w-]{30,}|xox[bap]-[\w-]{10,}"
    r"|cf[a-z]{1,2}t_[A-Za-z0-9]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY|eyJ[\w-]{15,}\.[\w-]{15,}\.|rone_[0-9a-f]{40}|django-insecure-\S{20,}"
)
SETTING = re.compile(r"""(?:ADDRESS_KEY|SECRET_KEY|ACCESS_KEY(?:_V2)?|ORIGIN_KEY|ADMIN_EMAILS|API_TOKEN|PASSWORD)["']?[ \t]*[:=][ \t]*["']?([^\s"',;)]+)""")
EMAIL = re.compile(r"[\w.+-]+@(?:[\w-]+\.)+[a-z]{2,}", re.IGNORECASE)
PUBLIC_EMAILS = {"hello@rone.dev", "founder@rone.dev", "noreply@anthropic.com"}
# Reserved for examples, plus the made-up ones of the tests.
EXAMPLE = re.compile(r"@(?:[\w-]+\.)*(?:example|test|example\.com|b\.co)$", re.IGNORECASE)


def _files() -> list[tuple[str, str]]:
    listing = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split("\n")
    return [(name, (ROOT / name).read_text(encoding="utf-8", errors="ignore")) for name in listing if name and (ROOT / name).is_file() and (ROOT / name).suffix not in BINARY]


def test_no_key_or_token_is_in_the_repository() -> None:
    # Names the file only: a failing test must not print the secret into a public log.
    assert [name for name, text in _files() if SECRETS.search(text)] == []


def test_no_private_email_address_is_in_the_repository() -> None:
    # The fixtures are the leagues' own public pages, with their contact addresses.
    assert [name for name, text in _files() if not name.startswith("tests/fixtures/") and any(mail.lower() not in PUBLIC_EMAILS and not EXAMPLE.search(mail) for mail in EMAIL.findall(text))] == []


def test_files_that_hold_secrets_are_ignored() -> None:
    for name in (".env", "edge/.dev.vars", "edge/admin/.dev.vars", "edge/admin/.dev.vars.production"):
        assert subprocess.run(["git", "check-ignore", "-q", name], cwd=ROOT, check=False).returncode == 0, name


def test_secret_settings_have_no_real_value() -> None:
    values = [(name, value) for name, text in _files() if name.endswith((".jsonc", ".json", ".example", ".toml", ".yml")) for value in SETTING.findall(text)]
    assert [name for name, value in values if not value.lower().startswith(("your", "https://your-", "[", "]"))] == []


def _script():
    spec = importlib.util.spec_from_file_location("new_address_key", ROOT / "scripts" / "new_address_key.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_a_new_address_key_opens_the_same_addresses() -> None:
    from app.core.security import CryptoManager

    code = f'A = b"{CryptoManager("old-key").encrypt("https://one.test").decode()}"\nB = b"{CryptoManager("old-key").encrypt("two").decode()}"\n'
    env, locked, count = _script().replace("DEBUG=True\nADDRESS_KEY=old-key\nX=1\n", code)

    key = re.search(r"^ADDRESS_KEY=(\S{40,})$", env, re.MULTILINE)[1]
    assert count == 2 and env.startswith("DEBUG=True\n") and env.endswith("\nX=1\n")
    assert [CryptoManager(key).decrypt(token.encode()) for token in re.findall(r'b"([^"]+)"', locked)] == ["https://one.test", "two"]


@pytest.mark.parametrize("env", ["", "ADDRESS_KEY=\nA=1", "ADDRESS_KEY=wrong"])
def test_a_missing_or_wrong_address_key_changes_nothing(env) -> None:
    from app.core.security import CryptoManager

    with pytest.raises(SystemExit, match="Nothing was changed"):
        _script().replace(env, CryptoManager("old-key").encrypt("x").decode())
