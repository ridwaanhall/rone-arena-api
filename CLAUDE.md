# Rone Arena API & Web

**Rone Arena API & Web** is a REST API and web interface for **Mobile Legends: Bang Bang** game data. It is an unofficial, community-maintained project with no affiliation to or endorsement by Moonton; the game name is used descriptively only, and the brand must never incorporate the "MLBB" or "Mobile Legends" marks.

Web UI conventions (design system, design language, JS layout) live in `src/app/web/CLAUDE.md`.
Release notes for non-technical readers live in `src/app/web/patch_notes.py`: they are shown on `/whats-new` and become the
body of each GitHub Release. Guides live in `src/app/web/guides.py`, their marked pictures come from
`scripts/guide_screenshots.py`. Project
skills in `.claude/skills/`: `release` (end to end), `bump-version`, `patch-notes`, `llms-txt`, `check-web-ui`
(browser screenshots at every tier), `brand-assets` (favicon, icons, share card) and `accept-showcase`.
For AI agents, `/llms.txt`, `/llms-full.txt` and a `.md` twin of every web page (`/index.md`, `/docs/heroes.md`, ...)
are generated in `src/app/web/llms.py`; the `llms-txt` skill keeps them current when pages or product facts change.

## Rebuild in progress (since 31 Dec 2026): read this first

The owner deleted the old Python Worker, its domain, secrets and R2 bucket to start again; that is not an outage. FastAPI Cloud is
no longer used either (owner's decision, 31 Dec): **`arena.rone.dev` is the only address**, on three Workers. What is written below about
"the Worker", the snapshot, Workers Cache, `ANSWERS` in Python and FastAPI Cloud describes the old setup, except where it is about the reader's CPU.

- **`rone-arena-reader`** (root `wrangler.jsonc`, `src/worker.py`, `src/app/reader.py`): the private Python Worker with the league
  parsers, the calculators and the player calls. No public address: only `edge/` reaches it, by the service binding `READER`. Its one secret
  is `ADDRESS_KEY`. Keep it small: no pages, no OpenAPI, nothing imported that a parser does not need (`tests/test_reader.py`).
- **The website is files**: `scripts/build_site.py` draws every page of `src/app/web` into `edge/site/` (not committed) before a
  deploy of `edge/`. Cloudflare sends them without running a Worker, free and outside the 100,000 a day. A page cannot depend on the visitor or the moment.
- **`edge/`** is the new public Worker (plain JavaScript, own `wrangler.jsonc`, `npm test`): `apps.js` (the rules for apps, keys and the day), `keys.js` (the gate, D1), `switches.js`, `answers.js`
  (stored answers, R2), `pages.js` (the home page and the open `/api` paths), `collector.js` (every minute, 3 paths at most), `index.js` (routing).
  A visitor's request never makes it fetch league or game data; only the calculators, the simulator and player calls go on to the reader.
- **The collector asks the reader** for the same `/api/esports/...` paths and keeps the bytes, so parsers stay here in Python. A new
  league endpoint must be added to `fixedJobs` or `linksIn` in `collector.js`, or it answers 503 `DATA_NOT_COLLECTED`.
  5 paths a run measured 8 to 17 ms of CPU; the free plan allows 10, so measure again before raising `JOBS_A_RUN`.
- **Admin** (`edge/admin/`, `admin.arena.rone.dev`, its own Worker `rone-arena-admin` on the same D1, deployed from `main` like the others; `npm run admin` to try it): apps, their keys (two at most,
  known by their hash; a copy locked with the admin's secret `KEY_LOCK` lets the owner copy a key again, `lock.js`), allowances, the day's use and the switches. Plain HTML forms, everything escaped by `html` in `html.js`;
  every removal or stop asks first. Two locks: Cloudflare Access, and the secret `ADMIN_EMAILS` checked against `ctx.access`. It must
  have no static assets (they hide `ctx.access`), and who may sign in is never written in this repository.
  It is always dark, with the dark tokens of `arena.css` (a test compares them). Crawlers get 403 there from a firewall rule of the zone, and nothing
  public may link to it.
- **The day** is 150,000 requests from 00:00 UTC (`DAY_TOTAL` in `edge/src/apps.js`, with why it is above the free plan's 100,000), split over the rows of `apps`: four of our own (`own = 1`: `website`, `no-key`,
  `pages`, `refused`) and the apps. The admin never gives more than is free. `no-key` ends on 31 January 2027 (`ends_on`; the terms say a key
  is required from 1 February). Use is written call by call until 10,000 a day, then one call in five, so counts on a busy day are a few percent off. Every other site
  on the account uses the same day unseen by this database: `refused` holds 20,000 for them.
- **Time is UTC everywhere** (owner's decision, 31 Dec): the admin, the maintenance page and every answer. An allowance is planned by date
  (`daily_limit`, `today_limit` on `today_day`, `next_limit` from `next_day`), so nothing has to run at midnight for it to change.
- **Analytics** (`edge/admin/analytics.js`): minutes and hours from `calls` (14 days; minutes sit in a JSON column of the hour's row, so
  counting writes no extra row), days, weeks (from Monday) and months from `usage` (400 days).
- **Security rules** (review of 31 Dec 2026, each with a test): the reader gets only the headers in `PASSED_ON` and bodies up to `MAX_BODY`; a refused call is
  counted as `error` or `not found`, never by its made-up address; sign-in tries are limited per game account (`SIGN_INS`); images are sent with a
  policy that runs nothing; paths taken from a league's page must pass `SAFE` in `collector.js`. The `website` share is for pages of this site and of Arena Academy, which
  any script can claim to be, so one visitor gets `VISITOR_LIMIT` of it a day. From 1 February 2027 a firewall rule of the zone (it holds the date itself) blocks calls
  without a key before they count in the 100,000; a new open path under `/api/` must be added to that rule. `scripts/build_site.py` writes the pages' security headers:
  an inline script is allowed by its hash (added by itself), but a new outside address a script calls must be added to `connect-src`, or the
  browser blocks it with only a console line. Outside scripts are pinned in `OUTSIDE` to one version and fingerprint.
- **Switches** (`switches` table, read once a minute): `maintenance` (with an optional end, at which it opens by itself: `stillOn`; the cron then clears the row), `high-traffic` (only callers without
  a key are refused) and `game-server` (player endpoints: the Worker says so to the reader in a header, trusted only there, by `IS_READER`).
- **Who may call the game's server** (`edge/src/gates.js`, owner's decision, 2 Jan 2027): every kind of game data has two switches, `visitors-<kind>` and `schedule-<kind>`,
  all off unless the admin turns them on. `collectGame` in `game.js` is the only way there and checks them; closed, answers come from the saved copies at any age, and what was never
  saved answers 503. The schedule takes one path a minute: lists, then every hero in turn. After a refusal's pause one call goes first. A new kind of game data goes in `GAME_APIS` and `apiOf`.
  On the public address these replace `IS_MAINTENANCE`, `IS_HIGH_TRAFFIC` and `USE_GAME_SERVER`, which still work for this app alone.
- **Deploys are automatic** (Workers Builds, one trigger per Worker, `main` only; watched files are set in Cloudflare, not here): the reader on `src/`
  and its config, `edge/` on `edge/src`, `edge/migrations`, `public`, `src/app` and `scripts/build_site.py`, the admin on `edge/admin` and `edge/src`.
  The `edge/` deploy runs new D1 migrations first. The three do not wait for each other, so a migration must also work with the code that is
  live: add first, and drop or rename in a later release. A new file outside those folders that a Worker needs must be added to its trigger.
- `docs/rebuild-plan.md` has the order of work, the switch-over steps and what still waits for the game's server.

## Working with the owner

- **Commit and push work without a version**: every finished change is committed and pushed to the working branch
  (never to `main`), **without** a version bump or patch notes; then **ask the owner whether to open a PR**. Open or
  merge a PR only when asked. Several features and fixes can share one branch and one release.
- **Bump at merge time, never before**: when the owner asks to merge, the bump (`bump-version`) and its patch notes
  (`patch-notes`) are the **last commit on the branch, right before the merge**. Every merge to `main` that ships a
  visible change must carry that bump: never merge without it, and never bump a branch that is not being merged now.
- An instruction such as "don't bump" or "don't merge" applies only to the task it was given for, not to later work.
- When the owner asks to merge, merge without waiting for the builds or checks to finish.
- **After every deploy, watch the Worker's errors for 30 minutes** and roll back if they jump (`release` skill, step 4):
  a preview never shows the 1102 limits, and both Nov 2026 incidents were our own releases.

## Configuration

- `IS_MAINTENANCE`: set to `true` to restrict the API and show the maintenance page on `/`.
- `IS_HIGH_TRAFFIC`: set to `true` to restrict the API and point callers at the high-volume host.
  Both default to `false` (fully available) when unset; maintenance wins when both are true, and
  `IS_AVAILABLE` in `config.py` is derived from them, not read from the environment.
- `USE_GAME_SERVER` (default `false`): when off, every `/api/user` endpoint stays in place but answers 503
  `USER_ENDPOINT_NOT_AVAILABLE` without calling the game's server (`require_game_server` in `api/dependencies.py`).
- Settings are read from `os.environ` (plus `.env` locally), and on Cloudflare Workers from the
  Worker's `env` binding (`from workers import env`), since `os.environ` is empty there.
- **Never show a real game account**: no real role ID, zone ID, player name or avatar URL in code, docs or example
  responses. Use placeholders such as `1234567890` / `1234` (Dec 2026: the owner's account sat in `config.py` and in
  the profile example, and kept getting strangers' sign-in codes). `test_no_real_game_account_in_the_project` enforces it.
- `USE_WSRV` (default `true`): every image URL, SVG included, goes through the wsrv.nl proxy. `core/images.py` rewrites
  upstream JSON (`core/http.py`), the OpenAPI examples, the esports schemas and web pages (`| image` template filter).
  `.ico` is never proxied (wsrv cannot serve it), and wsrv rasterises SVGs.
  Link-preview images (`og:image`, `twitter:image`: the default card and blog covers) are the exception: they go through
  `share_image_url` in `web/routers/root.py` and are served straight from the site; the same images shown on a page stay proxied.
- **No secrets in this public repository**: `tests/test_no_secrets.py` fails on keys, tokens and private email addresses.
- **`ADDRESS_KEY`** (the only secret the app must have; `SECRET_KEY` until Jan 2027) opens every address and number stored encrypted in
  `core/security.py`, the game's servers included (`game_base`, `ratings_base`, once `RONE_DEV_ACCESS_KEY` and `_V2`). With a wrong one the app
  starts and data endpoints answer 503 `NOT_CONFIGURED`. The old key was committed in December 2024, so everything was locked again with
  a new one. To replace it: `uv run python scripts/new_address_key.py` (see its docstring); key and code must be deployed together.
- **Version**: `PROJECT_VERSION` is hardcoded in `src/app/core/config.py` (not read from the
  environment). Bump it there and in `pyproject.toml` together for each release (the `bump-version` skill does this).
- **API URL**: `API_URL` in `config.py` is derived, not read from the environment:
  `http://127.0.0.1:8000/api/` when `DEBUG=True`, otherwise `{BASE_URL}api/`, so a deployment
  automatically calls its own host and the playground avoids CORS errors locally. There is no
  request-volume host switch.

- **Donations**: `DONATION_NOW` and `DONATION_PERIOD` (`core/config.py`; `DONATION_SINCE` is the period's first day. A new month shows $0 by
  itself, and a sponsor leaves the day after `until`: `edge/src/dated.js` for `/api` and `/api/buckme`, `data-since`/`data-until` in `arena.js` for the pages, both UTC; page twins wait for a deploy) and the goal's three stages, `DONATION_STAGES` ($100 services, $600 maintainer, $1,000
  RoneAI projects; `DONATION_TARGET` is the last) are the only place the numbers live; the support bar (counting toward the
  next stage), `/buckme`, `/api` and llms.txt read them. The bar has no close button.
- **Sponsors** (Dec 2026): the tiers and the one sponsor list live in `core/sponsors.py`
  (name, link, tier, start and end date, a full-colour and a one-colour logo under `public/images/sponsors/`). One price
  covers both Arena sites; App partners get the showcase badge (`showcase` key). Expired entries are hidden everywhere, and
  `page_cache.py` starts over each UTC day so they drop off. Sponsors never appear in a game-data answer or header, in
  `llms.txt`/`llms-full.txt`, or in a page twin other than `/buckme.md`; every link is `rel="sponsored noopener"`. Every place is always drawn
  (`sponsors.places()`, `partials/sponsors.html`; Arena Academy's `SponsorPlaces.tsx`): Title under the heading of both home pages and the
  docs, Title and Gold in a band on both home pages, Title, Gold and Silver in the docs and in every footer, an App partner on the
  showcase, all tiers on `/buckme`. An open place carries its tier's name ("Gold sponsor 2") and leads to `/buckme#tiers`, so
  a visitor sees where each tier shows; outside `/buckme`, pointing at one shows its price and perk (`.place-tip`, one per tier in the footer, placed by `arena.js`). Those names never reach llms.txt, a page twin or an API answer.
- **Support data is shared with Arena Academy**: the sponsor links live only in `core/support.py` (Buy Me a Coffee's
  membership page first: the only place that sells the tiers in dollars, since it can limit places; GitHub Sponsors takes simple
  support, once or $10 a month; Saweria and Sociabuzz take simple support in rupiah, never a tier: their terms rule out commercial payments, so a rupiah tier is agreed by email; PayPal and crypto wallets were removed, and `wallets` stays an
  empty list for older readers). `GET /api/buckme` (`api_support`, hidden from the schema, open in maintenance, public 300 s
  cache; the old `/api/support` 308-redirects to it, as `/support` 301s to the `/buckme` page) serves them with the goal, the
  tiers and the current sponsors; Arena Academy's `/buckme` page and its `.md` twin read it and keep no copy.

- **Rate limit and commercial use**: Cloudflare's dashboard rule on `arena.rone.dev` allows 25 requests per 10 s per IP
  on `/api/*` (a plain 429 above it). `EDGE_RATE_LIMIT_*` in `core/config.py`
  holds the numbers for the guide and llms.txt; `HOSTED_API_TERMS.md` states them too (a test keeps all three equal).
  Lowered from 50 (`EDGE_RATE_LIMIT_NORMAL`) on 31 Dec 2026 after the game's server blocked us; the owner sets it back to 50 once 3 months
  have passed without a block (rule and config together). The Free plan allows one such rule, counted per 10 s. Arena Academy's Worker calls
  share one address, so a custom "skip" rule leaves calls from Workers of the `rone.dev` zone out of the limit: keep it.
  Use is free, **funded by the community** (money pays the services, then the maintainer, the rest is saved for RoneAI
  projects); no paid plans (Dec 2026); the code stays BSD-3-Clause.
- **Where the usage rules live** (Dec 2026): `HOSTED_API_TERMS.md` and `HOSTED_API_TERMS.id.md` (the Indonesian one governs)
  are the only full copy: what is free, what needs permission, what is not allowed, what a permission covers, the yearly check.
  `NEEDS_PERMISSION`, `NOT_ALLOWED` and `CONDITIONS` in `web/permissions.py` repeat the English bullets for `/permissions`, its
  twin, `/permissions.json` and llms.txt (a test compares them). A change to these rules stays in this repository:
  rone.dev states only the general rule for every project and links here; its private `records/permissions.ts` (repository `rone-dev`) has the
  full records and the email texts, takes the conditions from `/permissions.json`, and `npm run permissions:check` there compares the two, so
  change the fields of the register in both repositories together; and Arena Academy states only the rules of its overlays and Live API. A change that limits free use is
  dated at least 30 days ahead under "Changes" in the terms and announced in the patch notes, and a permission keeps the
  conditions it was given with. Commercial use is asked to support the project at `/buckme`: always a recommendation, never a
  condition, and a sponsorship never gives permission. The not-allowed uses match what sponsors may not promote
  (`RULES` in `core/sponsors.py`).
- **Usage management, not paid plans** (2 Dec 2026; #164 is closed as not planned): the Cloudflare rule blocks an
  IP for 10 s once over the limit; a caller is known by its API key; a `User-Agent` is only a courtesy and proves nothing (HOSTED_API_TERMS.md). Patch-only
  reference data (`REFERENCE_PATHS` in `core/cache_headers.py`: items, emblems, spells, roles, ranks, `/api/heroes`,
  `/api/heroes/positions`, one patch by version and `/api/heroes/{hero}/patches`, which reads every patch: 6 to 8 s on a fresh Worker copy) is cached 6 h at the edge and in browsers; everything else keeps 5 min (the patch list and `/api/patches/latest` included, so a new patch shows there first). In Cloudflare
  analytics, `504 | earlyHintsCache` rows are Early Hints lookups, not failures callers see (so were the
  `504 | edgeWorkerCacheAPI` rows before 1.9.13 moved the edge cache to Workers Cache).

## Layout & Deploy

- App code lives in `src/app` (installable package, `[tool.fastapi] entrypoint = "app.main:app"`);
  web assets (CSS, JS, blog images) live in `public/`. Run locally with
  `uv run uvicorn app.main:app --app-dir src --reload` or `uv run fastapi dev`.
- **Production is a Cloudflare Python Worker** (`rone-arena-api`, custom domain `arena.rone.dev`):
  `wrangler.jsonc` points at `src/worker.py`, which wraps the FastAPI app with
  `workers.asgi.entrypoint`. `public/` is served as Workers Static Assets before the app runs.
- **Releases**: use the `release` skill. Tags and GitHub Releases are automatic: merging a version bump to `main`
  makes `.github/workflows/release-tag.yml` tag `X.Y.Z` (no `v`) and publish the release; never create them by hand.
- **Workers Builds** deploys on every push to `main` (`uv run pywrangler deploy`); other branches
  upload preview versions. pywrangler vendors `[project].dependencies` for Pyodide into
  `python_modules/`, so anything the app imports must be pure Python or Pyodide-built; keep
  server/CLI extras behind `sys_platform != 'emscripten'`.
- **Worker versions are locked in `pylock.toml`** (committed; written by pywrangler, never edited by hand). pywrangler
  resolves from `pyproject.toml`, ignoring `uv.lock`, but keeps every version `pylock.toml` already pins, so a deploy
  ships what was committed instead of the newest releases. Without it each deploy took the newest version a range
  allows. After changing `[project].dependencies`, run `uv run pywrangler sync --force` and commit the new lock. To
  upgrade, run `uv run pywrangler sync --force --upgrade`, check `python_modules/httpx/_transports/jsfetch.py` exists,
  call `/api/heroes` on `uv run pywrangler dev`, then commit. The tests fail when a dependency is missing from the lock
  or outside its range. `httpx` is also pinned to 0.28.1, the only one with a Workers build (`_transports/jsfetch.py`): 1.8.0
  shipped the then-new 0.29.0 from PyPI and every upstream call died with error 1102 importing `httpcore`. Check a pin
  change with `uv run pywrangler sync` and look for that file under `python_modules/httpx/`.
- Non-secret vars live in `wrangler.jsonc` (`vars`); the secret `ADDRESS_KEY` is listed under `secrets.required`, so a deploy fails
  loudly without it.
- Worker constraints: top-level imports run once at deploy time and are snapshotted (no
  randomness or network at import, e.g. the httpx client is created on first use). The snapshot has a memory cap:
  over it, the production deploy fails with error 10021 "Python startup exceeded memory limits" (preview uploads do
  not run this check, so a green PR preview proves nothing). 1.7.0 crossed it and 1.7.2 hit it again at the same size,
  so the limit sits right there: httpx (1.7 MB) and cryptography (0.8 MB) are
  never imported at startup (nor later on the Worker: next bullet), and bs4 (2.5 MB) is gone: imported on first use it ran fresh Worker copies out of resources
  (error 1102), so since 1.7.6 every scraper is regex-only and `beautifulsoup4` is no longer a dependency. The snapshot also holds what `warm()` builds
  (`app/web/warm.py`: the OpenAPI schema, about 3.6 MB live, the endpoint catalogs and the compiled templates), so
  more endpoints or longer OpenAPI descriptions cost snapshot memory too. Keep request-only libraries out of module
  scope, and before adding a heavy import or many endpoints compare `tracemalloc` after `import app.main` plus
  `warm(app)` with `click`, `rich` and `pygments` blocked in `sys.modules` (the Worker has no httpx CLI extras); sync routes
  run inline (the runtime SDK patches anyio's threadpool); web pages are cached per isolate
  (`app/web/page_cache.py`) to stay inside the per-request CPU budget.
- **CPU of a fresh Worker copy** (error 1102, outcome `exceededCpu`): a copy has about 2 s of CPU for all it does, plus about 10 ms per
  request, and when it is spent even a 15 ms request dies. The Worker has no compiled Python files, so a module imported during a
  request is compiled there: httpx 0.3 s, cryptography 0.16 s and anyio's asyncio backend 0.12 s were most of the first request of
  every copy. So the Worker never loads them (Dec 2026): requests go through its own `fetch` (`_worker_fetch` in
  `core/http.py`), route tokens are read with WebCrypto (`_worker_decrypt` in `core/security.py`), and no dependency uses `yield`
  (`tests/test_worker_cpu.py`). Both libraries still run everywhere else. Send upstream calls through `core/http.py` only.
- **Shared edge cache** (1.9.13): Workers Cache (`"cache": { "enabled": true }` in `wrangler.jsonc`, Wrangler 4.69+)
  sits in front of the Worker. It is tiered across data centers, joins identical requests that arrive together, follows
  `Cache-Control`, and a hit never runs Python, though it still counts as a Worker request. Its key includes the Worker
  version, so every deploy starts empty. It replaced the Cache API code in `src/worker.py` (1.7.2 to 1.9.12), which kept a
  separate copy per data center and hit about 1 to 9% of calls. Workers Cache keeps a `200` that says nothing about caching
  for 2 hours (a `404` for 3 minutes), so every answer must say what may be shared: see the next bullets.
- **Server cache for hero and academy data** (1.8.7, `core/upstream_cache.py`): `services/source.post_source` and the
  academy ratings reuse an answer for 10 minutes, and when the game's server answers 429 or 5xx they serve the last good
  one for up to 24 hours (header `X-Rone-Upstream-Cache: STALE`), leaving a blocked address alone for 60s between tries.
  Kept per process, at most 512 answers (32 on the Worker), never `code != 0`, never user or addon calls. It exists
  because the upstream firewall blocked FastAPI Cloud's address for most of a day. Cached answers are shared objects:
  do not edit them in place.
- **Answers kept in R2** (Dec 2026, `core/answer_store.py`, Worker only, binding `ANSWERS`, bucket `rone-arena-answers`): what
  `upstream_cache` serves when the game's server refuses and this copy has no answer in memory. Read only on a refusal, and
  only one good answer in ten is considered for saving, at most once a day each: R2's free plan has 1 million writes a month
  and Arena Academy's cache uses about 200,000 of them, while up to 250,000 hero and academy requests a day reach the Worker.
  A lifecycle rule on the bucket deletes objects after 30 days. The bucket must exist before a deploy. Raise `PREFIX` when
  the shape of the answers changes. FastAPI Cloud and previews have no store.
- **Blocked hosts and player data** (Dec 2026, after 16,644 uncached `/api/user` calls in an hour got the host blocked):
  after a WAF block that survives the retry, `core/http.py` sends that host nothing for 60 s and answers 429
  `UPSTREAM_RATE_LIMITED` itself (per process). A plain 429 pauses nothing: it may be about one account.
  The block page is logged once an hour per host and process (`upstream block: {...}` in the Worker's logs), with the upstream
  address, visitor IP and tokens cut out; the host is the start of its SHA-256. `core/account_cache.py` reuses a player's reads (`services/user.py`) for
  60 s, keyed by a hash of the token, with no stale copy; privacy updates and logout drop that token's entries, and
  sign-in calls are never cached. A new `/api/user` call that changes something must go through `_changing`.
- **Browser and shared caching**: `core/cache_headers.py` (`PublicCacheHeaders`) adds `Cache-Control: public, max-age=300,
  stale-while-revalidate=60` to successful `GET` answers under `/api/heroes`, `/api/academy`, `/api/esports/`,
  `/api/buckme` and the other `PUBLIC_PREFIXES` (news, media, lore, patches, search, feeds), so Workers Cache, callers' browsers and CDNs reuse them, and sets `Access-Control-Allow-Origin: *` on them
  (one stored copy serves every site, and it may come from a request without an `Origin`). Shared `GET` 200s also carry an `ETag`
  (a blake2b hash of the body) and answer a matching `If-None-Match` (weak comparison) with a bodyless 304 (1.10.0). Every other answer without its
  own `Cache-Control` gets `Cache-Control: private`: `/api/user`, `/api/addon` (the IP lookup is per visitor), requests
  with an `Authorization` or `Cookie` header, errors, `POST`s and web pages. A route that sets its own `Cache-Control` keeps
  it, and a new route that answers per visitor must not say `public`.
- **API calls in the browser**: `public/static/js/api.js` (`window.ArenaApi.request`) sends every call of the site's scripts to
  `data-api-base`: the public address, or the local server under `DEBUG`.

## Testing

```bash
pytest tests/
# Also hit the real upstream and assert on returned data:
LIVE_UPSTREAM=1 pytest tests/test_live_upstream.py
```

GitHub runs both suites (`pytest` and `npm test` in `edge/`) on every pull request and on `main` (`.github/workflows/tests.yml`), without any secret.
`tests/conftest.py` turns the network off unless `LIVE_UPSTREAM=1`, and without the real `ADDRESS_KEY` it swaps the stored addresses for made-up
ones; a test that must read the real ones is marked `real_key`, so it runs only on the owner's computer: run the suite there before a merge.

## Notable Implementation Details

1. **ContextVar dependencies**: set a ContextVar in a plain `async def` dependency (`bind_client_ip`), which needs no reset: each request
   has its own context. A sync one runs in a thread and does not reach the route; a `yield` one loads anyio's asyncio backend (see "CPU of a
   fresh Worker copy")
2. **Enum String Rendering**: `str(MyStrEnum.MEMBER)` returns `MyStrEnum.MEMBER`, not the value; use `.value` or normalize with property
3. **Jinja2 TemplateResponse Order**: Requires `(request, name, context)` order; using old order triggers TypeError
4. **Upstream Auth Returns HTTP 200 with Errors**: Always validate `code` field in response, not just HTTP status
5. **Upstream WAF answers bursts with an HTML 405**: `core/http.py` retries once, then returns 429 `UPSTREAM_RATE_LIMITED`. Don't fire many parallel upstream calls when testing; the block lasts minutes per address
6. **The upstream IP lookup is IPv4-only**: it answers an IPv6 address with `code: -1, data: ""`. `/api/addon/ip` answers IPv6 visitors from Cloudflare's `request.cf` geolocation instead (handed to the app by `src/worker.py` through a ContextVar)
7. **Esports endpoints scrape HTML, not JSON** (rules for every league: "Adding or changing an MPL league" below): `services/esports/` reads the league sites with targeted regexes only (no DOM parser; `beautifulsoup4` was removed in 1.7.6). Their base URLs are Fernet tokens in `EsportsSourceProvider` (`core/security.py`), so no host name appears in the repo; fixtures in `tests/fixtures/esports/` use `*.test` hosts. Parsed results are cached for 300s (`utils/ttl_cache.py`). The Indonesian schedule page is 2.4 MB (mostly pop-ups); building a BeautifulSoup tree of it used the Worker's whole CPU budget (Cloudflare error 1102, about 2s of CPU), so `indonesia.py` reads the weeks with targeted regexes. Since 1.7.5/1.7.6 the standings, playoff seeds, the Indonesian match page and the Philippine schedule and standings are regex-only too: importing bs4 on first use plus a tree on a fresh Worker copy failed with 1102 on every Philippine team request and about half the Indonesian requests, even for small tables. `tag_attr`, `element_text`, `class_block(s)`, `class_spans`, `child_divs`, `strip_comments` and `table_rows` in `common.py` replace the tree; `test_pages_are_read_without_beautifulsoup` makes bs4 unimportable. The Philippine
   match page (0.8 MB, five games in a playoff series) and its item-sequence responses hit the same 1102, so `philippines.get_match`
   reads them with regexes too (`balanced_div`/`div_block` in `common.py` slice the blocks; live markup splits attributes across lines,
   so patterns must allow `\s+` between them). Keep it that way; measure CPU with the Workers analytics (`workersInvocationsAdaptive`) rather than locally, where it looks about 5x cheaper. The Indonesian site's item images are presigned for 6h, so never cache longer. Playoffs (`/api/esports/{league}/playoffs`) come
   from the same schedule fetch as the regular season (ID: the `#playoffs` and `#standing-playoffs` blocks; PH: the first
   `#playoffs` block, since its cards are repeated lower on the page), so they cost no extra request. Undecided sides are
   `TBD` with the league's own logo, which is dropped (`logo: null`) so no league host leaks. Series length (`best_of`
   3/5/7; the lower bracket final and grand final are 7, found by round name in ID and as the last two matches in PH) drives `status`/`winner` on every match. PH games have no clock,
   so `duration_estimate` is total gold over gold per minute The Philippine item sequences are a CSRF-protected POST: the token comes from the match page and the request must carry that page's cookies explicitly (the pooled client's jar is shared across callers)

8. **Unfilled game-text placeholders**: the content source sometimes ships a text without the numbers the game fills in at
   run time (Retribution's `<Num9> kills or assists to gain <Num10> ...`, the boots' live `(Current: <#bv 25>)`).
   `core/game_text.py` (`clean_game_json`, applied in `services/source.post_source`, so every hero and academy answer)
   cuts the clause that needs a missing number and drops live counters. `skilldesc_text` keeps its placeholders: it is a
   template filled from `numdescribe`, and `skilldesc` beside it is already filled

9. **Standings formula (shared by every league)**: matches are first to 2 games; rank by match points, then net game wins,
   then head-to-head among the tied teams, else `unresolved`. `services/esports/standings.py` reproduces all four official tables
   exactly (`tests/fixtures/esports/season_snapshots.json` holds the four real seasons). Indonesia, the Philippines and
   Malaysia play a double round robin, Cambodia a single one; the simulator always starts from the league's real schedule. The `/api/esports/{league}/standings/simulate` and `/standings/calculate` tools and the
   `/esports/simulator` page all call that one engine, so the page has no ranking logic of its own. Playoff cut defaults:
   bottom 3 for Indonesia, bottom 2 for the Philippines and Malaysia, bottom 4 for Cambodia, 3 for custom. Head-to-head among 3+ tied teams and the PH tie-breaks
   are assumptions (no such tie exists in the data yet)

10. **News** (`/api/news`, `/api/news/{news_id}`, `services/news.py`): the official news page, from the same content
   source as the hero data (`post_source` under the hero base path) with the news source, object and five channel IDs as
   tokens in `UpstreamProvider` (`news*`). Without a channel filter the source also returns community posts, so every
   query, the single article included, is limited to the five channels (an unknown or community id is 404 `NEWS_NOT_FOUND`).
   Its `contain` filter reads a value wrapped in slashes as a regular expression, so `search_text` strips them: callers
   search plain text. The article names its `fields` so staff user names and internal captions stay out, and images in the
   HTML `body` go through wsrv on a copy (cached answers are shared). Totals differ by language (only posts titled in it).

11. **Lore** (`/api/lore/...`, `/api/heroes/{hero}/lore`, `services/lore.py`): the game's lore site, a separate API
   (base URL in the `lore_base` token of `UpstreamProvider`) that takes form POSTs with an empty `token=` (as the site
   sends) and a few GETs, through `upstream_cache`. Answers are reshaped: JSON-in-a-string fields decoded, images
   given `https:` and stripped of the sizing query before wsrv, text as `{"type": "text"|"image"}` blocks, every list
   item with a `detail` path. Its language codes differ (`ms`→`my`, `pt`→`pt_BR`; unknown codes fall back to English,
   so `LoreLanguageEnum` has only en/id/ms/pt/es; the hero and academy source has no Malay). The hero list is 0-based
   and fixed at 15 a page; the other lists take `page_size` up to 100 and give no totals (`has_more`); Hottest pages
   come back short with repeats. A missing hero or region is its `code: 404`, a missing collection `code: 0` with
   `data: []`; both are 404 `LORE_NOT_FOUND`. Skipped on purpose: the quiz, likes (writing), sign-in records and profile
   (they need a game account), the retired comic reader, and the language endpoint (it returns the caller's IP data).
   The service is imported on first use to keep it out of the Worker snapshot.

12. **Media** (`/api/media/videos`, `/videos/{id}`, `/fan-art`, `/fan-art/{id}`, `/banners`, `services/media.py`): the official
   site's video page, fan art page and home page carousel, all from the news source (`fetch_feed`/`fetch_post` in
   `services/news.py` are shared). Their channel ids and the banner object are tokens in `UpstreamProvider`
   (`video_channel_*`, `fan_art_channel_*`, `banner_object`), so docs examples must not repeat them (a banner's `url`
   carries a `channelid`). A video's `hero` list holds the hero's record id in the hero list, not its game id:
   `hero_record_id` looks it up for the `hero` filter. Fan art `body` is only `<img>` tags, answered as `images`
   (`url`, `width`, `height` from the sizing query, which is stripped); those pictures have no file extension, so they
   are proxied with `wsrv_url(..., image=True)`. Fan art posts carry no date, so their sort is `latest`/`popular` only.
   Banners add `target` (`/api/media/videos/{id}` or `/api/news/{id}`) when the link names a post.

13. **Only game data reaches an answer** (`core/public_fields.py`): `public_json` runs in `services/source.post_source` and on the
   academy ratings, so every hero, academy, news and media answer loses the source's internal fields (`_id`, `_object`,
   `sourceId`, `linkId`, `form`, `configId`, `createdUser`/`updatedUser`, `caption`, `uin`, `_createdAt`/`_updatedAt`): they
   carried the encrypted channel and object ids. Every `channel` list becomes `{key, title}` with our names (`_CHANNEL_KEYS`;
   `key` is the value the `channel` filter takes), and banner links lose `channelid` (`media.official_link`). OpenAPI examples
   go through `public_examples`, which never decrypts (the schema is built in the Worker snapshot, and decrypting loads
   cryptography): write example channels as `{key, title}`. A new field from the source that names an id or a staff member
   goes in `INTERNAL_FIELDS`.

14. **Patch notes** (`/api/patches`, `/api/patches/{version|latest}`, `services/patches.py`): the academy version list has
   version numbers only, so changes come from the news `patch` channel, every post titled with a version. Bodies follow one
   layout (heading per section, `[Name] (↑|↓|~)` per hero or item and per part, `old >> new` lines), read with patterns only;
   new and revamped heroes open with a line such as "New Hero: Dori - Shepherd of Smiles" and get `new`/`revamp`. Text outside
   the layout stays a note. Sections: a heading opens one (`group` = itself), a short plain line after an empty block opens a sub-section
   (`group` = the heading); `kind` comes from the group and `scope` is `all`, `mythical-honor` or `mode` (mode `>>` lines stay whole).
   A marked bracketed name ending in a hero ("[Classic Zilong] (↓)") is that hero with a `variant`, never the previous hero's part;
   some posts drop the brackets ("Zilong (↑)"), read only when the name is a hero. Older posts (1.8.56, 1.8.78) also
   drop them on parts ("Skill 2 (↑)", read as a part only while a hero is open), end a hero with an unmarked "Others" part,
   write a revamped hero's skills as plain lines, and put an empty block before every line (so any short line looks like a sub-heading). Always the English posts (the Indonesian list
   holds a user agreement titled with a version; Russian hero names do not match). `/api/heroes/{hero}/patches` reads every
   patch one after another, each parsed once a day. Some posts have no body (`has_text: false`). There is **no skin list**: `hero.data.heroskin` is empty
   for every hero and the official site has no skin data; wallpapers carry only `skin00`-style ids.

15. **Search, feeds and voice lines**: `/api/search` (`services/search.py`) matches heroes, items, spells and emblems against
   the lists their own endpoints fetch (same queries, so one cache) and asks the source for news and video titles. `/api/feeds/
   {news|videos|fan-art|lore|patches}.{rss|atom}` (`services/feeds.py`) link items to Arena Academy pages with the API URL as
   their id; lore items have no date, so Atom gives them the start of the day (the body and ETag stay the same all day).
   `/api/heroes/{hero}/voice` is the lore page's one quote and recording (the same audio in every language; a hero without a
   lore page is 404 `LORE_NOT_FOUND`). Docs pages of endpoints filed under a group they are not prefixed with drop `/api`
   (`/docs/addon/search`).

## Adding or changing an MPL league (esports scrapers)

Four leagues today: Indonesia (`id`), the Philippines (`ph`), Malaysia (`my`) and Cambodia (`kh`). Rules for any league:

1. **Official sites only**: a league's own site, copyright Moonton. Fan sites, wikis and aggregators are out. Today no
   other country has one (Singapore's is gone, the Middle East and North Africa site only sells tickets).
2. **Never type a league host anywhere tracked**: code, tests, fixtures, docs, commit messages, PR text. A base URL
   exists only as a Fernet token in `EsportsSourceProvider` (`core/security.py`), made in a throwaway shell with
   `CryptoManager(ADDRESS_KEY).encrypt(url)`; add the getter and the host's SHA-256 to `HOST_DIGESTS` in
   `tests/test_esports.py`, also computed in a shell. The secrecy tests find leaks by those digests (every tracked file,
   OpenAPI, the website, llms.txt, the new answers) and, with `ADDRESS_KEY` set, by decrypting. Fixtures use `*.test`
   hosts and drop presigned or credentialed URLs. Images or links on the league's own domain must not reach an answer:
   Cambodia's logos are served by `/api/esports/kh/images/{name}` (`cambodia.get_image`) for that reason.
3. **CPU budget on the Worker (error 1102, about 2 s of CPU)**: the budget belongs to a Worker copy, not to a request:
   its own start and every request it serves draw on it, so a request on a nearly
   spent copy dies within milliseconds. The outcome is `exceededCpu`, not memory. Read a big page with `fetch_text`
   (`request_text` in `core/http.py`), or `fetch_page` where cookies are needed: both take the whole body in one step on the Worker. httpx's Workers
   transport suspended Python for every 4 KB, which cost more than parsing the 2.4 MB Indonesian schedule. Parse only the
   part an answer shows (`Season` and `_Statistics` in `indonesia.py`, `cached_property` per part). Never add a DOM parser (bs4 was removed in 1.7.6: its
   first-use import pushed fresh Worker copies into 1102). Never build a tree; slice with `balanced_div`/`div_block` and read with targeted regexes (allow `\s+`
   between attributes). Parse once per fetch, cache the result 300 s (`ttl_cache(CACHE_SECONDS)`), and let one fetch
   feed several endpoints. Locally: Malaysia's 0.9 MB schedule parses in about 0.03 s, a match in about 0.005 s,
   a Cambodian week page in about 0.002 s. Confirm on the Worker with `workersInvocationsAdaptive`.
4. **Answer with the shared schemas** (`schemas/esports.py`): an undecided side is `TBD` with `logo: null`, `best_of`
   3/5/7 (`mark_finals` when the league names no rounds), `start_at` in UTC from the league's own time zone. An unknown
   match is 404 `MATCH_NOT_FOUND`, never a 500 (a 500 makes the Worker redirect to the backup host).
5. **CSRF-protected AJAX**: take the token and cookies from the page and pass the cookies explicitly (the pooled client's
   jar is shared). Malaysia's match details need neither: a plain GET of its match-detail fragment.
6. **Checklist for a new league**: token + getter (+ `all_base_urls`), `LeagueEnum`, `services/esports/<country>.py`,
   `<X>_ELIMINATED` in `common.py` + `DEFAULT_ELIMINATED`/`_season` in `simulation.py`, router endpoints and the
   simulate docs/examples, the standings page tab and `standings.js` (`LEAGUE_NAMES`, `edits`, `eliminated`),
   `llms.py`, `web/credits.py` (`ESPORTS_SOURCES`), fixtures + tests + `season_snapshots.json`, this file, patch notes.
7. **Credits name the league, never the host** (`web/credits.py`, shown in the footer, `/llms.txt` and the README).

8. **Teams** (`/api/esports/{id,ph,my,kh}/teams` and `/teams/{team_id}`, plus `/api/esports/kh/players/{player_id}`): one shared answer (`TeamDetailResponse`); the
   helpers in `common.py` (`social_links`, `normalize_role`, `find_team`, `find_standing`, `team_matches`) give every league
   the same socials, role spelling, 404 `TEAM_NOT_FOUND`, standing row and match list (taken from the cached schedule,
   never from the team page). `team_id` is the slug of the league's team page; `name` is the short name the schedule uses.
   Indonesia: list `/en/teams`, page `/en/team/{id}` (roster only); player photos are on a subdomain of the league host,
   so they are served by `/api/esports/id/images/{team_id}/{file}` (`indonesia.get_player_photo`). A photo is looked up in
   `_roster` (the team page alone), never through `get_team`, which also parses the 2.4 MB schedule: on a fresh Worker
   copy that cost an image request a 503 (1.7.4). Philippines: list
   `/teams`, page `/team/{id}` (description, achievements, roster from hidden inputs). Malaysia: the list comes from the
   home page's standings links, page `/team/{id}` (about 330 KB: regexes only) has birth dates, nationality (from the
   flag file), hometown, previous team, archetype, tier, socials and season stats per member. Cambodia: list = the cards
   on `/teams` (same fetch as the standings, `_teams_page`; short names matched by full name), page `/teams/{id}` has
   profile facts, a hand-typed achievement list (`_achievement` reads it best-effort), season and career team stats and
   members with a `player_id`; `/players/{id}` has the biography, team history and stats. Icons on a league's own
   host (roles, tiers) are dropped.

9. **Season statistics** (`/api/esports/{id,ph,my,kh}/statistics/{teams,players,heroes}`, plus ID and KH `hero-pools`,
   `player-pools`, `mvp` and MY `savage-maniac`): one fetch per league, parsed once and cached (`_statistics()` in each
   module), read with patterns only. ID `/en/statistics` (1.9 MB, about 0.1 s to parse locally; its sections are tab
   panes, and only the first player table is read, the rest repeat it per team) writes decimals with a comma ("2,31"):
   `stat_float`/`stat_int` in `common.py` read both styles. Teams are found by logo file or by the photo's folder
   (`/player/BTR/`), and photos are served by the same `/api/esports/id/images/` route (`get_player_photo` also looks in the
   statistics page). PH `/data` (0.7 MB) has the rankings (averages) and the only pick and ban rates. MY's tables sit at
   the bottom of `/teams` (0.8 MB): rows link the team page, the lane comes from the row's `col-player-role-*` class,
   and there are no leaderboards. KH has one page per tab (`/statistics?tab=teams|players|heroes|hero-pools|player-pools|mvp`,
   the pools about 0.9 MB each), the same sections as ID; teams are matched by logo file, a player pool's team comes from
   the player table, and hero portraits (`heroes/square/`) go through `/api/esports/kh/images/` like logos and photos.
   Match logos with `image_file_key` (`common.py`) only: in production an answer's logo is wrapped by wsrv.nl
   (`https://wsrv.nl/?url=<encoded>`), which tests do not do by default, and 1.7.0 shipped KH statistics with no teams
   for that reason (`test_kh_statistics_find_teams_when_logos_come_back_through_the_image_proxy` turns the wrapping on).
   Standings are left to the existing standings endpoints.

League notes:
- **Malaysia**: one fetch of `/schedule` gives the 8 weeks and the playoff days (round names carry the series length,
  "(BO5)"), one of `/` the standings (the table marks 6 playoff and 2 eliminated rows). Match ids are the schedule's
  numeric detail ids. The match fragment's four figures per lane are labelled wrongly by the site; their real order is
  hero damage, gold, tower damage, damage taken. It prints the same emblem and talents for both players of a lane, so
  Malaysian players have no emblem or talents.
  The match fragment comes in two versions at random (about 2 in 5 fetches get the bad one, Oct 2026): the bad one
  repeats team 1's KDA for team 2 (`kda-content me-2`), and its real numbers are nowhere in it. `get_match` checks
  that each side's player kills add up to its score and fetches again, up to `_MATCH_TRIES` (6); a game still wrong is
  left out, as is a game published without heroes (empty `alt`). A long team name is cut with dots in the fragment ("iG ........"); `_team_name` drops them.
- **Cambodia**: single round robin, 10 teams, 5 weeks; one page per week (`?stage=regular&week=N`), streamed React
  markup (day headings hold `<template id="P:x">` placeholders filled by `<div hidden id="S:x">` cards later in the
  page); since Nov 2026 a finished week is served whole, with the cards right under each heading, so `_days` reads both.
  Images: the host resizes under `/cdn-cgi/image/<options>/`; logos moved into `teams/` (Nov 2026) and photos are in
  `players/`, and `/api/esports/kh/images/{teams|players/}<file>` keeps that folder. Standings from `/teams`; playoffs from `?stage=playoffs` (empty until the bracket is published); seeds are the
  top 6 (`KH_ELIMINATED = 4`, the format of past seasons). Today's matches show LIVE instead of a time. No match details.

## Branding & Trademark Constraints

The project was rebranded from "MLBB Public Data API" to **Rone Arena** because the MLBB /
Mobile Legends marks belong to Moonton and cannot be used as this project's brand identity.

- **Never** put `MLBB`, `Mobile Legends`, or `Bang Bang` in the product name, domain, repo name,
  package name, OpenAPI tag, or any other source-identifying position.
- The official name stays **Rone Arena API** (owner's decision, Dec 2026: "Arena API" alone is too generic to own). Only Arena
  Academy's interface shortens it to "Arena API"; this site, the terms, the credit line, the badge and GitHub never do.
- Naming the game **descriptively** ("data for the game Mobile Legends: Bang Bang") is fine and
  intentional - that is nominative fair use.
- The `Origin`/`Referer` headers pointing at `https://www.mobilelegends.com` in `src/app/core/http.py`
  are **required by the upstream service** - never rewrite them in a branding sweep.
- Upstream CDN asset URLs (`akmweb.youngjoygame.com/.../mlbb/...`) inside OpenAPI response examples
  are real upstream paths - leave them alone.
- Guide slugs are pinned in `src/app/web/guides.py`; keep a slug when a title changes. Addresses that moved
  redirect from `src/app/web/routers/redirects.py`.
