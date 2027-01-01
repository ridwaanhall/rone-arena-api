# Rone Arena API

[![Live](https://img.shields.io/badge/API-Live-brightgreen?logo=fastapi&logoColor=white)](https://arena.rone.dev)
![License](https://img.shields.io/github/license/ridwaanhall/rone-arena-api?logo=bsd&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.12+-blue?logo=python&logoColor=white)

A free, unofficial REST API for **Mobile Legends: Bang Bang** game data: heroes, win rates, builds, counters,
academy guides, player records, and pro league results and rosters (MPL Indonesia, Philippines, Malaysia and
Cambodia). JSON answers, a free API key per app, and a web page with a request form for every endpoint.

> Unofficial and community-maintained. Not affiliated with or endorsed by Moonton; the game is named only to
> describe the data.

## Use it

| | |
| --- | --- |
| Base URL | `https://arena.rone.dev/api` |
| Docs | [arena.rone.dev/docs](https://arena.rone.dev/docs): every endpoint with a form, answer and code snippets |
| OpenAPI | [Swagger UI](https://arena.rone.dev/api/docs) · [ReDoc](https://arena.rone.dev/api/redoc) · [openapi.json](https://arena.rone.dev/api/openapi.json) |
| Guides | [arena.rone.dev/guides](https://arena.rone.dev/guides) |
| For AI agents | [llms.txt](https://arena.rone.dev/llms.txt); every page also has a `.md` twin |
| Built with it | [Showcase](https://arena.rone.dev/showcase) |
| Releases | [What's new](https://arena.rone.dev/whats-new) |

```bash
curl -H "X-API-Key: $RONE_ARENA_KEY" https://arena.rone.dev/api/esports/id/standings
```

- Heroes are addressed by ID or name (`1` or `miya`).
- `user` endpoints need a sign-in token (`Authorization: Bearer <jwt>`); everything else is public.
- Each app sends its own free key in the `X-API-Key` header. From 1 February 2027 requests without one are refused:
  the [terms](HOSTED_API_TERMS.md#rate-limit) say how to get it.

### What reaches the game server

When player endpoints are enabled, live `/api/user/*` calls to Moonton include the caller's public IP in
`X-Forwarded-For`, plus `User-Agent` and `Accept-Language` when available. If your backend calls the API, Cloudflare
sees your backend's address. The API ignores IP headers supplied by your app. Cloudflare makes the connection
and Moonton decides how to use the forwarded headers.

The API keeps your Rone API key and browser cookies out of these requests. Player authentication still uses
the game's own code or token. Cached answers, scheduled collection and calculators send no visitor details to Moonton.

### Hero and academy data

The collector saves successful public responses in R2. It rotates through all 17 game languages for shared lists.
The edge sorts and paginates complete lists, and joins rank statistics with localized hero names by ID.
New combinations can fill on demand. After two hours, the API can serve a saved response while refreshing it.

### When was this data collected?

Check the HTTP response header, for example `X-Rone-Fetched-At: 2027-01-01T16:32:39.856Z`.
It records the UTC time of the saved snapshot. Older imports without a source timestamp use their R2 upload time.
The timestamp stays with the data on cache hits. For a result assembled from multiple lists, the oldest input
determines the displayed time. A failed refresh leaves the last good answer in place, so a daily game update
may take longer to appear. The playground shows **Data fetched** beside the response status. The timestamp
is optional and lives outside the JSON body, so existing clients can keep their response models.

In a browser, use `response.headers.get("X-Rone-Fetched-At")`. A missing header means the collection time is unknown.
See [ReDoc](https://arena.rone.dev/api/redoc) for status codes and response schemas.

The collector sends no player credentials or visitor headers. A refusal pauses collection for that source and leaves
existing answers available. The separate ratings service can return `503` when the publisher has no data available.

For a complete hero patch refresh, run `python scripts/collect_hero_patches.py` in the configured local environment.
It reads each article once and prepares all histories using the same parser as the API. After a successful run, upload
the manifest with `wrangler r2 bulk put rone-arena-answers --filename .wrangler/patches/manifest.json --remote --content-type application/json --concurrency 4`.
Patch histories are always in English. Versions without article text appear in `without_text`.

Use the HTTP status first, then the JSON `code`. Successful game responses use `200` with code `0`.
Conditional reads can return `304` without a body. Invalid parameters return `422`, unknown resources `404`,
unsupported methods `405`, and rate limits `429`. An invalid upstream response returns `502`, unavailable
data returns `503`, and an upstream timeout returns `504`. Respect `Retry-After` when present.

## Rules

Free to use, funded by the community. Personal projects, community tools and your own stream are fine. Earning money
with the API, or using it for a company, needs written permission, and some uses are not allowed:
[arena.rone.dev/permissions](https://arena.rone.dev/permissions) lists both and shows how to ask. If you earn with it, we
recommend supporting the project at [arena.rone.dev/buckme](https://arena.rone.dev/buckme); permission never depends on it.

- **Credit is required** wherever you show the data:
  > Data from [Rone Arena API](https://arena.rone.dev). Game data © Moonton.
- **Rate limit**: 25 requests every 10 seconds per IP on `arena.rone.dev` for now (normally 50, see the [terms](HOSTED_API_TERMS.md#rate-limit)). Send requests one at a time and cache
  what you can.
- **User-Agent**: also name your app, for example `MyApp/1.0 (+https://example.com)`. The key is what identifies it.

Full rules: [HOSTED_API_TERMS.md](HOSTED_API_TERMS.md).

### Python clients and HTTP 403

Cloudflare's [Browser Integrity Check](https://developers.cloudflare.com/support/troubleshooting/http-status-codes/cloudflare-1xxx-errors/error-1010/)
can reject Python's default `urllib` user agent before a request reaches the hosted API. An HTTP 403 response
with Cloudflare error `1010` comes from that check. The API's JSON error codes and rate limit headers are
unavailable in this case. Identify your app honestly in the `User-Agent` header. If the block persists, report
the Cloudflare Ray ID and UTC time to the operator. Never include your API key in a report.

## Data and licence

Game data comes from Moonton's publicly available game services; esports data from the official public sites of
MPL Indonesia, MPL Philippines, MPL Malaysia and MPL Cambodia. Names, marks and assets belong to their owners.

The code is [BSD 3-Clause](LICENSE). Keep the credit to Moonton and to ridwaanhall or RoneAI in projects built
from it. Support the project at [arena.rone.dev/buckme](https://arena.rone.dev/buckme).

<details>
<summary>Local Development (internal)</summary>

### Setup

```bash
# use this if already have pyproject.toml and uv.lock
uv sync
cp .env.example .env
```

### Run

#### Development

```bash
uv run fastapi dev
```

#### Production

```bash
uv run fastapi run
```

#### Deploy

The API has two parts (being rebuilt: [docs/rebuild-plan.md](docs/rebuild-plan.md)):

- **The reader** (`src/app/reader.py`, a private Python Worker) reads league pages and game data. It has no public address.
- **The public Worker** in [`edge/`](edge) (`arena.rone.dev`) checks API keys, sends stored answers, and serves the website, which
  `scripts/build_site.py` draws into files first.

```bash
cd edge && npm install
npm test
npx wrangler d1 migrations apply rone-arena --local && npm run dev   # try it locally
npm run deploy
```

### Test

```bash
pytest
```

### Environment Variables

- `ADDRESS_KEY` (required: it opens the encrypted addresses in `core/security.py`; with another value the app starts, but the data endpoints answer 503 `NOT_CONFIGURED`)

See `.env.example` for full configuration.

</details>
