"""Print the GitHub Release body for one version, from the project's patch notes.

Used by .github/workflows/release-tag.yml so the release on GitHub, and with it the
`/whats-new` page, says the same thing as `src/app/web/patch_notes.py`:

    python3 .github/scripts/release_notes.py 1.8.0
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any

NOTES = Path(__file__).resolve().parents[2] / "src" / "app" / "web" / "patch_notes.py"


def _load():
    spec = importlib.util.spec_from_file_location("patch_notes", NOTES)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def render(entry: dict[str, Any], sections: tuple[tuple[str, str], ...]) -> str:
    lines = [str(entry["summary"])]
    for key, heading in sections:
        points = entry.get(key) or []
        if points:
            lines += ["", f"### {heading}", "", *[f"- {point}" for point in points]]
    return "\n".join(lines) + "\n"


def main(argv: list[str]) -> int:
    version = argv[1] if len(argv) > 1 else ""
    module = _load()
    for entry in module.PATCH_NOTES:
        if entry["version"] == version:
            sys.stdout.write(render(entry, module.SECTIONS))
            return 0
    print(f"No patch notes for version {version!r}.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
