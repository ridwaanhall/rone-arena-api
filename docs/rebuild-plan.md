# Rebuild plan

Started 31 December 2026. The Cloudflare side of the API was removed on purpose that day, to build it again without
the weaknesses below. This is a plan, not a description of what runs today.

## What was wrong

1. Every answer that was not cached called the game's server while the visitor waited. Many visitors meant many
   calls, and the game's firewall blocked us.
2. The store of last good answers was added after the block had started, so it was empty when it was needed.
3. Callers were told apart by their `User-Agent`, which anyone can copy.
4. One Python Worker held the API, the website, the docs and the esports parsers, close to its memory and CPU limits.

## The one rule of the new version

**A visitor's request never calls the game's server or a league's site.** A scheduled collector fetches and stores.
The API only reads the store.

```text
schedule -> collector -> store (R2) -> API -> visitors
```

- More visitors no longer means more calls to the source.
- When a source refuses, the API keeps answering with the last stored copy and says how old it is.

## Parts

**Public Worker** (`edge/`, JavaScript, `arena.rone.dev`). Checks the caller's key, sends stored answers from R2, and runs
the collector. It parses no pages, so it stays inside the free plan's 10 ms of CPU.

**Collector** (inside that Worker, every minute). Picks at most 3 paths that are due and asks the reader for them, one after
another. Schedules and standings are due every 10 minutes, statistics every 2 hours, teams every day, a finished match every 2 weeks.
- When a source refuses, it leaves that source alone: 1 hour, then twice as long each time, up to a day.
- It never changes address, uses a proxy or hides who is calling. If a source keeps refusing, that data stays old.
- A bad or suddenly empty answer never overwrites a good one.

**Store** (R2). One object per answer, exactly the bytes visitors get, with the time it was fetched (`X-Rone-Fetched-At`).
Data that was never collected answers 503 `DATA_NOT_COLLECTED`, never an empty list.

**Reader** (`rone-arena-reader`, Python, no public address). Reads and cleans the league pages for the collector, and works out the
calculators. Only the public Worker can call it.

**Website**. Every page is drawn once before a deploy (`scripts/build_site.py`) and sent as a file. Files are free and do not count in the 100,000 a day.

**Keys** (D1). Each app sends its own key in `X-API-Key`. It is known by its hash. A second copy is
locked with a secret of the admin alone (`KEY_LOCK`), so the owner can copy a key again. An app has its own daily
allowance and up to two keys, and can be paused without touching other apps.

**Admin** (`edge/admin/`, its own Worker behind Cloudflare Access). Apps, keys, allowances, the day's use and the switches.

One exception to the rule: the standings simulator is worked out by the reader, which reads the league's schedule at most
once every 5 minutes, however many people use it.

## What stays, changes and goes

| Part | Plan |
|---|---|
| Esports parsers and the standings engine | Stay, in the reader. The collector calls it instead of a visitor |
| Esports answer shapes, tests and fixtures | Stay |
| Hero, academy, news, media, lore and patch code | Queries stay. The live call moves to the collector |
| Text clean-up, public fields, image proxy | Stay, applied before storing |
| The old Python Worker | Became the private reader, without pages |
| FastAPI Cloud, the second address and the redirect to it | Gone (31 December) |
| Permissions, terms, sponsors, support page | Stay |
| Player data (`/api/user`) | The endpoints stay, turned off by `USE_GAME_SERVER=false`: they answer 503 `USER_ENDPOINT_NOT_AVAILABLE` and call nothing |

Free filters cannot all be stored. Hero and academy data start with the combinations people use most, in English and
Indonesian; the rest is added while the collector stays within its daily number of calls.

## Order of work

1. Store, collector and esports for the four leagues.
2. Keys and limits.
3. Hero list, positions and ranking. The only copies we still have are from 30 December and hold the first 20 of 134
   heroes, so they are good for testing, not for visitors.
4. The other hero, academy, news, media, lore and patch data.
5. The website and docs on top of the new API.

**Realistic for 1 January:** steps 1 and 2: an esports API with keys. The esports sources answered on 31 December.

**Not realistic for 1 January:** steps 3 and 4 wait for the game's server to answer us again, and nobody can promise when, and step 5 needs its own checks in a browser.

## Limits to design for

Cloudflare's Workers Free plan allows 100,000 requests a day for the whole account, 10 ms of CPU a run, and 100,000 rows
written a day in D1. So:

- The daily limits of all keys together have to stay under the account's limit.
- **A refused request still counts as a request.** One busy app that keeps calling without a key can use up the whole day for
  every Worker on the account. A firewall rule on the zone has to stop such calls before the Worker (step 4 below).

## Switching over

1. Create the database, the bucket and the Worker, only when the owner says so (`npx wrangler d1 create rone-arena`,
   `npx wrangler r2 bucket create rone-arena-answers`, `npx wrangler d1 migrations apply rone-arena --remote`, `npm run deploy`).
   No secret is needed.
2. Wait about 3 hours while the collector fills the store, then compare it with the app.
3. Put the admin online: `npm run deploy:admin` in `edge/`, the secrets `ADMIN_EMAILS` and `KEY_LOCK`, and a Cloudflare Access policy for the same
   addresses. Without either it opens for nobody. Make the first keys there.
4. Done on 31 December: a firewall rule on `arena.rone.dev` blocks every `/api/` path except the league data, `/api/addon/`, the docs and the
   support data. Change the rule when hero data is back.
   Calls from our own Workers (Arena Academy) are not stopped by it: they reach this Worker and get its 503.
5. Done on 31 December, 15:59 UTC: `arena.rone.dev` points to `rone-arena-edge`.
6. Done on 31 December: create `rone-arena-reader`, set its secret `ADDRESS_KEY`, and connect both Workers to the repository (Workers Builds): the reader
   from the root (`uv run pywrangler deploy`), then `edge/` (`npx wrangler deploy`). The reader goes first: `edge/` is bound to it.
7. Done on 31 December: 23 answers compared; the reader uses 6 to 540 ms of CPU a call, and none of 131 was stopped. Watch `exceededCpu`:
   if it appears, move the heaviest parsers to JavaScript. The FastAPI Cloud app can go once this has run for a while.
8. Merge, so the terms and the docs name the keys. From then on a push to `main` deploys both.
9. From 1 February 2027 a key is required by itself (the last day of `no-key` in `apps`); the admin's Switches page can move it. The terms ask for 30 days' notice before a key is required.

## Decided on 31 December

- Every app needs a key. Until 1 February 2027 apps without one share a daily limit.
- The player endpoints stay but are turned off.
