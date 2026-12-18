---
name: release
description: Ship a Rone Arena release end to end (version, patch notes, PR, the automatic tag and GitHub Release after merge). Use for "release", "ship", "cut X.Y.Z", a missing tag or release, or backfilling one.
argument-hint: "[version, e.g. 1.4.0]"
---

# Release Rone Arena

Tags and GitHub Releases are created by CI. Never create a tag or release by hand for a new version.

> **Notice: bump only at merge time.** Work is committed and pushed without a version. The bump and patch notes
> are made only when the owner asks to merge, as the **last commit before the merge**, and a merge to `main` must
> never go without them. Do not bump a branch that is not being merged now.

## 1. Prepare on a branch

Run this section only when the owner has asked to merge: it is the last step before the merge.

1. Branch off `main` (`release/X.Y.Z`, or ride on the feature branch being released). The branch's work is
   already committed and pushed without a version.
2. Pick the version unless one was given (`$ARGUMENTS`): patch for fixes only, minor for new features or
   endpoints, major for breaking API changes. One PR ships one version: if the branch already bumped to an
   unreleased version, update that entry instead of bumping again.
3. Run the `bump-version` skill (`pyproject.toml`, `src/app/core/config.py`, `uv.lock`).
4. Run the `patch-notes` skill (`src/app/web/patch_notes.py`; the newest entry must equal `PROJECT_VERSION`).
5. If product facts changed (base URL, auth, errors, pages), run the `llms-txt` skill.
6. Check: `uv run pytest tests -q`.

## 2. Open the PR

Commit with the repo's gitmoji style (`🔖release: Bump version to X.Y.Z`), push, open a PR to `main` (if none is
open yet), then merge. The bump commit is the last one on the branch: nothing is pushed between it and the merge.
Before merging, check the PR's newest commit is the bump; a PR without one is not merged.

## 3. After merge (automatic)

- Workers Builds deploys `main` to `arena.rone.dev` (`uv run pywrangler deploy`).
- `.github/workflows/release-tag.yml` runs on pushes to `main` that change `pyproject.toml`.
  `.github/scripts/release_tag.py` tags the merge commit `X.Y.Z` (no `v`) only when the version went **up**
  compared with the commit before the push and no tag of that name exists, then publishes a GitHub Release
  whose body is that version's patch notes followed by generated notes (merged PRs since the previous
  release), marked latest. `/whats-new` reads these releases.
- Same or lower version, an existing tag, or any other branch: nothing happens. The old `4.x` tags predate
  the rename and are never compared.
- FastAPI Cloud (`arena.fastapicloud.dev`, the "Primary" host) is connected to the GitHub repo and deploys `main`
  on the same push; nothing to run by hand. Check `/api/openapi.json` there reports the new version.

## 4. Watch the first 30 minutes (not automatic)

A preview never proves a deploy: the 1102 limits, the memory snapshot and httpx's Workers build only show in
production. Both incidents of Nov 2026 were our own releases (1.8.0 broke upstream calls for 3 hours, 28 Nov;
1.8.6 left `/api/heroes/rank` and `/positions` failing for 1.5 days), found only later in analytics.

1. Note the deploy time (`GET /accounts/{account}/workers/scripts/rone-arena-api/deployments`).
2. For 30 minutes after it, compare the Worker's error share with the hour before: GraphQL
   `workersInvocationsAdaptive` (`scriptName: "rone-arena-api"`, by `status`), or the Workers observability
   events (`$workers.outcome != "ok"`, grouped by `$workers.event.path` and `scriptVersion`).
3. Call `/api/heroes?size=5`, `/api/heroes/rank?size=200&days=7`, `/api/heroes/positions?size=200` and one esports
   endpoint on `arena.rone.dev`: each must answer 200 with data.
4. Roll back when the error share is clearly above the hour before (as a rule, over 2% of requests, or one
   endpoint failing most of its calls): in the dashboard, Workers > rone-arena-api > Deployments, deploy the
   previous version. Then fix on a branch and release again. FastAPI Cloud keeps serving meanwhile.
5. Tell the owner the result in one line: "1.x.y: errors 0.3% before, 0.4% after, OK" or what was rolled back.

## Backfill a missing release

First automatic release: 1.2.3. For an older tag without a release:

```bash
gh api repos/ridwaanhall/rone-arena-api/releases/generate-notes -f tag_name=X.Y.Z --jq .body > notes.md
gh release create X.Y.Z --verify-tag --notes-file notes.md --latest=false
```

## Troubleshooting "no tag appeared"

Read the `release-tag` workflow log: it prints the decision. Usual causes: the version did not go up, the
tag already exists, or the push did not touch `pyproject.toml`.
