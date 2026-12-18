---
name: bump-version
description: Bump the Rone Arena project version everywhere it lives (config.py, pyproject.toml, uv.lock). Use only right before merging to main (the last commit before the merge), or when the user says "bump/update the project version". Never during work in progress.
---

# Bump the project version

> **Notice: only right before a merge to `main`.** Never bump while work is in progress on a branch, and never as
> part of finishing a feature or fix. Bump only when the owner has asked to merge, as the last commit before the
> merge (the `release` skill). Every merge to `main` that ships a change must carry a bump.

The version is hardcoded in two places that must always match, plus the lockfile:

1. `PROJECT_VERSION` in `src/app/core/config.py`
2. `version` under `[project]` in `pyproject.toml`
3. `uv.lock` (the `rone-arena-api` entry), refreshed with `uv lock`

## Steps

1. Read the current version from `pyproject.toml`.
2. Pick the new version (semver) unless the user gave one:
   - patch: fixes only
   - minor: new endpoints, groups or features, backwards compatible
   - major: breaking API changes
3. Edit both files above to the same new value.
4. Run `uv lock` so `uv.lock` follows.
5. Run `uv run pytest tests -q` and confirm it passes.
6. Verify no stale version is left: grep for the old version in `pyproject.toml`,
   `src/app/core/config.py` and `uv.lock`. Do not touch blog posts or tests that
   mention older versions in their text; those describe past releases.
7. Add the matching entry with the `patch-notes` skill (the newest entry in `src/app/web/patch_notes.py` must
   equal the new version; a test enforces it).
8. Commit as `🔖release: Bump version to X.Y.Z`, push, and merge straight after (the owner asked to merge, or you
   would not be bumping). Nothing else is committed between the bump and the merge.
9. Do not create the git tag by hand. When the bump reaches `main`, `.github/workflows/release-tag.yml` tags the
   commit `X.Y.Z` (no `v`) if the version is higher than before the push and the tag does not exist. Other
   branches never create tags. It then publishes a GitHub Release for the tag with generated notes (the
   merged pull requests); edit the release on GitHub afterwards to add highlights if wanted.
