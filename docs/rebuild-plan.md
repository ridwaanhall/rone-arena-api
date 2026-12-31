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

**Collector.** Runs on a schedule and does a small, fixed number of calls each time, one after another.
- When a source refuses, it stops at once and waits before the next try: 1 hour, then twice as long each time, up to a day.
- It never changes address, uses a proxy or hides who is calling. If the game keeps refusing, that data stays old.
- A new answer replaces a stored one only when it is complete. A bad answer never overwrites a good one.

**Store.** One JSON object per answer in R2, with the time it was fetched.

**API.** Keeps today's paths and answer shapes, so an app changes its key and nothing else.
- Every answer from the store carries its fetch time.
- Data that was never collected answers 503 with a clear message, never an empty list.

**Keys.** Each app sends its own key in a header. Only a hash of the key is stored. A key has its own limit and can be
switched off without touching other apps.

## What stays, changes and goes

| Part | Plan |
|---|---|
| Esports parsers and the standings engine | Stay. They run in the collector instead of in a visitor's request |
| Esports answer shapes, tests and fixtures | Stay |
| Hero, academy, news, media, lore and patch code | Queries stay. The live call moves to the collector |
| Text clean-up, public fields, image proxy | Stay, applied before storing |
| In-memory cache of live answers, R2 fallback, redirect to the backup host | Go. The store replaces them |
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

Cloudflare's Workers Free plan allows 100,000 requests a day for the whole account, cache hits included, 10 ms of CPU a
run, 50 calls to other sites a run and 5 schedules. So:

- Each key gets a daily limit, and the sum of them has to stay under the account's limit.
- Reading a stored answer must do almost no work: send the stored bytes, do not parse them.
- The collector handles one league or a few answers a run. The largest league pages are the main risk and are
  measured first; if one does not fit, its parser is cut into smaller runs.

## Switching over

1. Everything is built and tested on a branch. The current host on FastAPI Cloud keeps running unchanged.
2. The new Worker and its store are created only when the owner says so, and the owner sets the secrets.
3. The collector fills the store before the address goes live.
4. After the switch the Worker's errors are watched for 30 minutes.
5. The old host still calls the sources live, so it is switched to the store or turned off right after.

## Open questions for the owner

1. **Keys**: for every app, or only for apps with a lot of traffic? Recommended: every app. A limit per address cannot see
   an app on many phones: each phone has its own address and asks for little, while together they are most of the traffic.
   The website keeps working without a key.

Decided on 31 December: the player endpoints stay but are turned off (see the table above).
