"""Replace ADDRESS_KEY: lock the hidden addresses in `src/app/core/security.py` with a new key.

    uv run python scripts/new_address_key.py

It reads the current key from `.env`, writes the new one there and never prints either. Afterwards put the new key from
`.env` into the secret of the Worker `rone-arena-reader`, then commit and deploy `security.py`: the app needs both to change together.
"""
from __future__ import annotations

import re
import secrets
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

ROOT = Path(__file__).resolve().parent.parent
LINE = re.compile(r"^ADDRESS_KEY[ \t]*=[ \t]*(.*?)[ \t]*$", re.MULTILINE)
TOKEN = re.compile(r"gAAAAA[\w=-]+")


def replace(env: str, code: str) -> tuple[str, str, int]:
    """The new `.env`, the new source and how many addresses were locked again."""
    import base64
    import hashlib

    def cipher(key: str) -> Fernet:
        return Fernet(base64.urlsafe_b64encode(hashlib.sha256(key.encode()).digest()))

    found = LINE.search(env)
    current = found[1].strip("\"'") if found else ""
    if not current:
        raise SystemExit("There is no ADDRESS_KEY in .env. Nothing was changed.")
    new_key = secrets.token_urlsafe(48)
    old, new = cipher(current), cipher(new_key)
    try:
        locked, count = TOKEN.subn(lambda token: new.encrypt(old.decrypt(token[0].encode())).decode(), code)
    except InvalidToken:
        raise SystemExit("The ADDRESS_KEY in .env does not open the stored addresses. Nothing was changed.") from None
    return LINE.sub(lambda _: f"ADDRESS_KEY={new_key}", env), locked, count


def main() -> None:
    env_file, code_file = ROOT / ".env", ROOT / "src" / "app" / "core" / "security.py"
    if not env_file.exists():
        raise SystemExit("There is no .env here. Nothing was changed.")
    env, code, count = replace(env_file.read_text(encoding="utf-8"), code_file.read_text(encoding="utf-8"))
    env_file.write_text(env, encoding="utf-8")
    code_file.write_text(code, encoding="utf-8", newline="\n")
    print(f"Done: {count} addresses are locked with a new key, and .env holds it.")
    print("Next: copy ADDRESS_KEY from .env to the secret of the Worker rone-arena-reader, then commit src/app/core/security.py.")


if __name__ == "__main__":
    main()
