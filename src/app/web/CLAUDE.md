# Web UI (`src/app/web`, assets in `public/`)

- **Styling**: One hand-written design system, `public/static/css/arena.css`: tokens first
  (light "paper" and dark themes), then components (`.button`, `.input`/`.select`, `.toggle`,
  `.tabs`, `.ruled` tables, `.section`, `.endpoint`, `.method--get|post`, `.menu`, `.modal`,
  `.prose`). No build step, no Tailwind. Restyle through the tokens.
- **Design language ("field manual")**: the API presented like a printed reference. Black ink on
  paper, ruled lines instead of cards, section titles in a left margin column, Archivo (condensed
  width for headings, normal for body) and IBM Plex Mono for data. One highlighter accent
  (`--mark`, chartreuse) used only behind marks, on the primary button, and on selected states;
  never as text colour. Data colours carry meaning (win/loss/info). Light is the designed default;
  dark follows the system or the toggle. Anything on `--mark` takes `--mark-ink` text (dark in
  both themes); never put `--ink` text or borders on the green, since `--ink` turns light in dark mode.
- **Typography**: font sizes in `rem` (the reader's browser setting scales them); body 1rem at
  1.55 line height, running text capped near 70ch, headings `text-wrap: balance`, paragraphs
  `pretty`, numbers tabular. Form controls stay at 16px on touch screens (iOS zooms below that)
  and drop to 15px only with a fine pointer.
- **SEO**: `_shared_context` sets `canonical_url` from `BASE_URL` + path (never the request host
  or query) and `is_indexable` only on the production host; other hosts render `noindex`.
  `/sitemap.xml` (in `routers/root.py`) lists home, docs, esports, guides, showcase, what's new,
  support and every endpoint page; `robots.txt` points at it and keeps crawlers off `/api/`
  (each hit costs an upstream call).
- **Page chrome**: one sticky `.chrome` block holding the support bar (no close button), the top bar and the section tabs
  (`{% block subnav %}`), then content. `arena.js` slides the bar out on scroll down and back on any scroll up, at the top of
  the page and on keyboard focus; without scripts the bar scrolls away and the rest stays. A long page's contents (guide steps, releases,
  showcase sections) is a `.cbar` in that block (`partials/contents.html`, `arena.js`): "Step 2 of 4", the section name, a progress line and a
  list that drops down; guides keep a side column instead from 1024px. Docs pages put the endpoint picker in the same place below 1024px.
  `--head-h` (written by `arena.js`) is the header's height below the bar, so anchors land under it; never add a `scroll-margin-top`. Search (`/`, Ctrl K)
  reads `/search-index.json`. The footer status follows `SERVICE_STATUS_KEY`.
- **First visit**: nothing opens by itself. The home page has a "New here?" row (three places to start, by goal, right under the
  opening), and an endpoint's own page has a "Show me how" button that starts `public/static/js/tour.js`: four steps that point at the
  real field, send button, answer and code. A link ending in `#show-me-how` starts it too ("Send your first request" uses it). It stores nothing, never blocks the page, and moves on by itself when the answer arrives.
- **Guides** (`web/guides.py`): each step may show `public/images/guides/<image>.png` with numbered marks
  explained below it. `scripts/guide_screenshots.py` takes the pictures; after changing a pictured page,
  run it again. Pictures are served from the site, not the image proxy, so their text stays sharp.
- **What's new** (`web/releases.py`): GitHub Releases, cached an hour, with `patch_notes.py` as the fallback.
- **Moved addresses** redirect permanently from `web/routers/redirects.py`; `/api/...` never moves.
- **Icons & share card**: the "R" on a `--mark` tile in `public/favicon.ico` and `public/images/icons/`; the
  1200x630 link-preview cards are `public/images/og/`, one per kind of page, drawn from `CARDS` in `web/seo.py`.
  Rebuild or change them with the `brand-assets` skill.
- **Page metadata** (`web/seo.py`): a route picks its card and schema.org type through `_page(card=..., schema=...)`.
  Titles are unique across pages; `/esports` points its canonical address at `/esports/id`.
- **One address** (Jan 2027): `arena.rone.dev` is the only host. `api.js` sends every call to `data-api-base`; there is no host switch and no backup host.
- **Pages are files**: `scripts/build_site.py` draws every page into `edge/site/` before a deploy. A page may not depend on the visitor or on the
  moment; a new page must be in the sitemap (or in the script's list) and a new redirect in the script's `REDIRECTS` (`tests/test_build_site.py`).
- **Markdown twins / llms.txt**: every page links its `.md` twin and `/llms.txt` from `<head>`
  (`markdown_url` in `_shared_context`). A new HTML page needs a builder in `llms.py` and a route in
  `routers/llms.py`; `test_every_sitemap_page_has_a_markdown_twin` enforces it (see the `llms-txt` skill).
  `web/negotiation.py` answers a page request preferring `Accept: text/markdown` with its twin at the same URL and
  adds a `Link` header (twin + `/llms.txt`) and `Vary: Accept` to every page. `robots.txt` allows `/api/openapi.json`.
- **Screen tiers**: mobile < 640, tablet 640+, laptop 1024+, monitor 1440+ (1320px page),
  extra 1920+ (1480px page, root text 17px). Check all five, light and dark, after layout changes
  (the `check-web-ui` skill screenshots them).
- **Avoid generic AI-template tells** (enforced in part by `test_ui_avoids_generic_ai_template_tells`):
  Inter/Geist/Space Grotesk, purple or neon-on-dark palettes, glows and radial halos, glass/blur,
  gradient text, badges or eyebrow labels above headlines, icon tiles over headings, identical card
  grids, huge stat rows, nested cards, pulsing dots, decorative terminals, slogan copy, em dashes.
  Prefer real data (the home page loads live rankings) over decoration.
- **Showcase**: `src/app/web/showcase.py` maps pages of each community project to the endpoints they
  call, with `contributors` as `(name, link)` pairs; rendered on `/showcase`. Our own sites (`OWN_PROJECTS`) come first and are the only ones on `/`;
  community projects are a free, text-only listing with `nofollow` links, so it never competes with the sponsor places. What a listing takes is
  `RULES`, repeated in the issue form. A test fails if
  a listed endpoint stops existing. Submissions arrive through `.github/ISSUE_TEMPLATE/showcase.yml`;
  accept them with the `accept-showcase` skill.
- **Permissions** (`/permissions`, `.md`, `/permissions.json`): `src/app/web/permissions.py` lists every written permission
  for commercial use of the Rone Arena API (only this API), as `HOSTED_API_TERMS.md` promises. New ones carry C1 to C7. Add one when a permission is
  granted (next `P-YYYY-NNN`); never delete one, change its `status` to Withdrawn or Ended. No email, phone or traffic figure
  in any field, and `contact` (a person's name) only with `contact_consent: True`; tests enforce both. A project is known by its own API key (condition C3), so no User-Agent is published, and never a key or part of one;
  set `key_seen` to the month the admin first shows a call with it. An event carries `event`
  (`from`, `until`) and its status follows those dates. The request email (`REQUEST_EMAIL`, built from `_REQUEST_LINES`, with
  `KINDS` A to D matching `NEEDS_PERMISSION`) is the only copy: `/permissions.json` serves it and Arena Academy links to the page.
- **Updates channel**: `UPDATES` (`core/support.py`, the RoneAI Updates WhatsApp channel; served as `updates` by `/api/buckme`,
  which Arena Academy and rone.dev read) is linked in the footer and on What's new as "updates", never "support": it is one-way. Drawn in ink, never WhatsApp green.
- **JavaScript**: Vanilla JS, no build tools. `public/static/js/arena.js` (theme, nav, session/JWT cache,
  modals; exposes `window.ArenaWebAuth`), `public/static/js/home.js` (live rankings table) and
  `public/static/js/playground.js` (endpoint forms, readable/raw/code response tabs). Asset URLs are
  cache-busted with a content hash (`ASSET_VERSION` in `src/app/web/routers/root.py`).
