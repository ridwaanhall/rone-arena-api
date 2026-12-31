# Hosted API Terms of Service

These are the service terms for calling the hosted API at `arena.rone.dev` and
its second host, `arena.fastapicloud.dev`, which runs the same code.
They are separate from the source-code licence in [LICENSE](LICENSE), which
governs the code rather than the service.

Site-wide terms are at <https://rone.dev/terms>, including liability, governing
law (the Republic of Indonesia) and how changes are made. Where this document is
more specific about the hosted API, it governs.

An Indonesian version is in [HOSTED_API_TERMS.id.md](HOSTED_API_TERMS.id.md). If the two
differ, the Indonesian version governs.

## Independence and non-affiliation

Rone Arena is an independent, community-maintained project. It is **not**
affiliated with, endorsed by, sponsored by, or operated by Shanghai Moonton
Technology Co., Ltd.

"Mobile Legends: Bang Bang", "MLBB", and all related names, marks, logos and
in-game assets are trademarks of their respective owners. They are used here
descriptively, to say what the data is about, and not as an identifier of this
project. The project was renamed from "MLBB Public Data API" in 2026 for exactly
that reason.

The service reads publicly accessible endpoints and re-serves the data in a
structured form. The underlying data belongs to its original publisher and all
rights remain with them.

## No warranty

Data is provided as-is, with no warranty of accuracy, completeness, timeliness
or availability. Verify anything consequential against the official source
before relying on it. The maintainer accepts no liability for decisions made on
the basis of this data.

## No service level

This is a free public endpoint. There is no uptime commitment.

- Endpoints may be rate limited, moved, or withdrawn.
- The service publishes two restricted states, and they mean different things.
  **Maintenance** means the work is here and there is nowhere else to send you.
  **High traffic** means this host is shedding load and names a failover host in
  the response body. If you retry on a 503, read `alternative_endpoint` rather
  than assuming a host.
- Handle a 503 properly and cache what you can. If your product cannot tolerate
  the endpoint being unavailable, talk to us before you depend on it.

## Rate limit

`arena.rone.dev` allows **25 requests every 10 seconds per IP address** on its
API paths (`/api/...`). Web pages are not counted. A request over the limit is
answered with HTTP 429 before it reaches the API, and that address is blocked for
10 seconds: wait, then send requests one at a time. The limit may change; this section will say so.
Keep to the same pace on `arena.fastapicloud.dev`, and do not spread requests over several
addresses to get around the limit.

**Each app also has a daily limit** on `arena.rone.dev`. An app with its own API key may send
1,000 requests a day, and more if we agree on it with you. Apps without a key share 10,000 requests a day
between all of them. The count starts again at 00:00 UTC; over it, the API answers 429 with the code
`DAILY_LIMIT_REACHED`.

**An API key is free.** Write to <hello@rone.dev> with the name of your app, what it does and how
many requests a day you expect. Send the key in the `X-API-Key` header, use one key per app, and
keep it out of public code. We may switch off a key that breaks these terms.

**This is a temporary, lower limit.** The normal limit is 50. We lowered it on 31 December 2026,
after the game's own server blocked us on 30 December. It returns to 50 once 3 months have passed
without the game's server blocking us; a new block starts the 3 months again. Until then the
number may move a little up or down, and this section always gives the current one.

A 429 with the code `UPSTREAM_RATE_LIMITED` in a JSON body is different: the
game's own service is throttling, and waiting a few minutes is the answer.

Answers can be cached: most public data carries a `Cache-Control` header with
`max-age=300`. Caching on your side is the simplest way to stay under the limit.

## Deprecation

Endpoints are marked `deprecated` in the OpenAPI schema rather than removed
without notice. A deprecated endpoint still answers and receives no further
work. Read the schema if you want to know what is on the way out — that is what
the flag is for.

## Acceptable use

- Identify your app. Send a `User-Agent` that names it and says how to reach you,
  for example `MyApp/1.0 (+https://example.com; me@example.com)`. We use it to
  contact you before we limit anything. Requests without one still work today,
  but may get a lower limit later, announced in advance.
- Do not send traffic that degrades the service for others. Automated load that
  does may be blocked without notice.
- Do not use the service to build anything that violates the terms of the game
  it describes, or that targets or harasses individual players.
- Player-facing endpoints require the player's own authentication. Do not use
  them against accounts that are not yours.
- If players sign in through your app, use their code and token only to show them their own
  data. Do not keep the code, and do not sell, share or publish a player's data without their
  consent. Under data protection law you are responsible for the player data you handle.
- Do not run a public proxy or mirror that gives others access to this API. Caching answers
  for your own project is fine, and so is running your own copy of the code.
- Do not present your project as Rone Arena, RoneAI or an official partner. The credit below
  says where the data comes from, nothing more.

## Attribution

A visible credit is **required** wherever you show data from this service, in
an app, a website, a stream overlay or a published dataset:

> Data from [Rone Arena API](https://arena.rone.dev). Game data © Moonton.

Put it where a reader of the data can see it, such as a footer, an about page or
the corner of an overlay. A shorter form ("Data: Rone Arena API") is fine where
space is tight, as long as it links to <https://arena.rone.dev> or names it. The
source-code licence asks for the same credit in projects built from the code.

## Use: free, funded by the community

The hosted API, like every service RoneAI hosts, is free to use, funded by the
community: money pays the services first, then the maintainer, and the rest is
saved for RoneAI projects. No RoneAI project charges for access, and sponsors
get the same API and limits as everyone else
(<https://arena.rone.dev/buckme>). In return, the API is for use that does not
make a profit from it.

These rules cover the data however you get it from the service: the API, its feeds, or the
pages of its website.

**Allowed without asking**, with the credit above shown:

- personal projects, community tools, study and research;
- an individual's own live stream or video, even when the platform pays that
  person gifts, ads or memberships;
- donations or tips that pay a project's running costs, as long as they do not
  buy any access, feature or reward.

**Needs written permission from RoneAI:**

- selling a product built on the data (paid apps or bots, subscriptions, paid tiers);
- ads, sponsorship, affiliate or top-up links in an app, website or bot that shows the data;
- a public page or app run by a company or shop, even if it sells nothing there;
- paid-entry tournaments, sponsored shows, and broadcasts run by a company or
  organisation.

A free project that later starts to earn money asks first, before it starts.

**Not allowed.** We do not give permission for:

- reselling the raw data or access to this API;
- buying, selling or renting game accounts, and boosting services;
- gambling or betting of any kind;
- cheats, or any other tool that breaks the game's terms;
- promoting crypto tokens.

**How to ask.** Copy the request on <https://arena.rone.dev/permissions>, answer every line and
send it to <hello@rone.dev>. Its questions are the ones we need to decide, so a complete request
gets one clear answer; if a line is missing, we ask for it once. The project's owner asks, or
someone allowed to act for it, and we may ask you to show that. We answer
within three business days, and asking costs nothing. Only our written reply is a
permission: no answer yet is not a yes. We may say no, and then we say why, and you may ask
again once that has changed. A community
tournament that makes no profit is always given permission, unless it is on the list above.

**What a permission covers.** A permission is for the project and the use it names, and may
carry conditions. It cannot be passed on to another project or owner. It covers the use of
this service only: it gives no rights to the game's data, names, logos or images, which
remain Moonton's, and the holder makes sure the project follows Moonton's terms. It is not
an endorsement, and it does not raise the request limit. A new way of earning money, or
another app or site, needs our written yes first. We decide on the answers in the request: if
one that matters was not true, the permission may end at once.

**Events.** A permission for a tournament, show or broadcast is for the dates it names and ends
by itself after the last one. An organiser may ask for a whole season at once. An event that only uses
Arena Academy's overlays sends no requests of its own, so it gets no User-Agent.

**Not public yet.** A project without a public address may ask, and is listed without one. It
sends us the address before it opens to the public, and its 30 days to be seen start when it
first uses the API.

Every permission is listed publicly at
<https://arena.rone.dev/permissions>: the project, holder, country, use, User-Agent,
dates and conditions, never an email address, phone number or traffic figure, and a
person's name only if they agree. A project that makes no profit needs no permission, but
may ask to be listed.

**Keeping it correct.** Tell us before the project changes its owner, its address or how it
earns money. Once a year we ask whether the details are still right; if there is no answer
within 30 days, the permission ends. We write to the contact email in the request, so keep it
working. The contact's name and email are used only to manage the permission, and deleted when
you ask or a year after it ends.

**When it ends.** We may withdraw a permission with 30 days' notice, or at
once if its conditions are broken. By the day it ends, the use that needed it stops.

**Your User-Agent.** With the permission we assign a User-Agent, such as
`MyProject/1.0 (+https://example.com; P-2026-001)`. It names your project and contains
your permission number, so your traffic can be told apart and checked every month. Send it
exactly, on every request, and never put an email address in it: it is published. A
permission is listed as Pending until that User-Agent is seen in our traffic, then Active;
if it is not seen within 30 days, the permission ends. The number is public and proves nothing by
itself: sending another project's User-Agent gives no permission and breaks these terms.

**Please support the project.** If you earn money with the API, we recommend supporting it at
<https://arena.rone.dev/buckme>, and every permission we give for commercial use asks this too.
Support pays for the hosting and the time that keep the API free for everyone, and sponsors are
thanked there and on the home pages. An app can read the same links from
`GET https://arena.rone.dev/api/buckme`. It is a recommendation, not a condition: your
permission never depends on it.

**Sponsorship and permission are separate.** A sponsorship, an App partner's included, does
not give permission for commercial use, and a permission or a listing in the showcase is not a
sponsorship.

**If these terms are broken**, we may block the traffic or ask for the use to
stop or be removed. We usually write first.

**Free use stays** as described here.

**The source code is different.** These terms cover the hosted service. The code
in this repository is under the BSD 3-Clause licence in [LICENSE](LICENSE), and
that licence, not this document, says what you may do with the code itself,
including running your own copy. The game's data stays Moonton's there too.

## Changes

A change that limits free use is announced at least 30 days before it applies, here and on
<https://arena.rone.dev/whats-new>. It never reaches back to earlier use, or to a permission
already given: that permission keeps the conditions it was given with, unless its holder agrees
to new ones. The one exception is the rate limit after the game's server blocks us: it can be
lowered at once, for a time, to keep the service working for everyone (see "Rate limit").

**New from 1 February 2027.** Until then the earlier terms apply.

- Every app sends its own API key (see "Rate limit"). Requests without one are refused.
- `arena.fastapicloud.dev` has the same pace as `arena.rone.dev`, and the limit may not be
  avoided with several addresses.
- No public proxy or mirror of the API.
- The rules for player data in an app that players sign in to.
- A public page or app of a company or shop needs permission, even if it sells nothing there.
- The uses listed under "Not allowed" are not given permission, and are not allowed for free
  projects either.

## Takedown

If you represent the data source or hold a mark this project touches, and you
want something changed or removed, contact us and it will be actioned. You do
not need a lawyer to make the request and we will not require one to act on it.

Tell us what the material is, where it is, and what right you are relying on.
We answer within three business days and say what we did.

## Security

Report vulnerabilities to <founder@rone.dev>. Do not open a public issue for a
security problem. Scope, safe-harbour terms and what is out of scope are at
<https://rone.dev/security>.

## Contact

- Operator: PT RoneAI Teknologi Internasional (RoneAI), Boyolali Regency, Central Java, Indonesia
- Maintainer: ridwaanhall
- General and commercial enquiries: <hello@rone.dev>
- Security: <founder@rone.dev>
- Website: <https://rone.dev>
