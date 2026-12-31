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
| Base URL | `https://arena.fastapicloud.dev/api` (primary) or `https://arena.rone.dev/api` (mirror, same code and data) |
| Docs | [arena.rone.dev/docs](https://arena.rone.dev/docs): every endpoint with a form, answer and code snippets |
| OpenAPI | [Swagger UI](https://arena.rone.dev/api/docs) · [ReDoc](https://arena.rone.dev/api/redoc) · [openapi.json](https://arena.rone.dev/api/openapi.json) |
| Guides | [arena.rone.dev/guides](https://arena.rone.dev/guides) |
| For AI agents | [llms.txt](https://arena.rone.dev/llms.txt); every page also has a `.md` twin |
| Built with it | [Showcase](https://arena.rone.dev/showcase) |
| Releases | [What's new](https://arena.rone.dev/whats-new) |

```bash
curl https://arena.fastapicloud.dev/api/heroes/miya
```

- Heroes are addressed by ID or name (`1` or `miya`).
- `user` endpoints need a sign-in token (`Authorization: Bearer <jwt>`); everything else is public.
- If one host answers 5xx or times out, call the other.

## Rules

Free to use, funded by the community. Personal projects, community tools and your own stream are fine. Earning money
with the API, or using it for a company, needs written permission, and some uses are not allowed:
[arena.rone.dev/permissions](https://arena.rone.dev/permissions) lists both and shows how to ask. If you earn with it, we
recommend supporting the project at [arena.rone.dev/buckme](https://arena.rone.dev/buckme); permission never depends on it.

- **Credit is required** wherever you show the data:
  > Data from [Rone Arena API](https://arena.rone.dev). Game data © Moonton.
- **Rate limit**: 25 requests every 10 seconds per IP on `arena.rone.dev` for now (normally 50, see the [terms](HOSTED_API_TERMS.md#rate-limit)). Send requests one at a time and cache
  what you can.
- **User-Agent**: name your app and a contact, for example `MyApp/1.0 (+https://example.com; me@example.com)`.

Full rules: [HOSTED_API_TERMS.md](HOSTED_API_TERMS.md).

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

- **This app** runs on FastAPI Cloud, which is connected to the GitHub repository: every push to `main` deploys it.
- **The public Worker** in [`edge/`](edge) (`arena.rone.dev`) checks API keys and sends stored answers. It is deployed by hand:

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
