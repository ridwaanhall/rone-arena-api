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

`arena.rone.dev` allows **50 requests every 10 seconds per IP address** on its
API paths (`/api/...`). Web pages are not counted. A request over the limit is
answered with HTTP 429 before it reaches the API, and that address is blocked for
10 seconds: wait, then send requests one at a time. The limit may change; this section will say so.

A 429 with the code `UPSTREAM_RATE_LIMITED` in a JSON body is different: the
game's own service is throttling, and waiting a few minutes is the answer.

Answers can be cached: most public data carries `Cache-Control: public,
max-age=300`. Caching on your side is the simplest way to stay under the limit.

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

**Allowed without asking**, with the credit above shown:

- personal projects, community tools, study and research;
- an individual's own live stream or video, even when the platform pays that
  person gifts, ads or memberships;
- donations or tips that pay a project's running costs, as long as they do not
  buy any access, feature or reward.

**Needs written permission from RoneAI:**

- selling the data, access to it, or a product built on it (paid apps, bots,
  subscriptions, paid tiers);
- advertising in an app, website or bot that shows the data;
- paid-entry tournaments, sponsored shows, and broadcasts run by a company or
  organisation;
- buying and selling of any kind through it, such as accounts, items or
  services.

**How to ask.** Write to <hello@rone.dev> using the email on
<https://arena.rone.dev/permissions>: the project's name and address, the holder and
country to show, what it does, how it earns money, and roughly how many requests a day it
will send, plus a private contact name and email. We answer
within three business days, and asking costs nothing. A community tournament
that makes no profit is always given permission. Permission is given in writing, for the project it
names, and may carry conditions. Every permission is listed publicly at
<https://arena.rone.dev/permissions>: the project, holder, country, use, User-Agent,
dates and conditions, never an email address, phone number or traffic figure, and a
person's name only if they agree. We may withdraw it with 30 days' notice, or at
once if its conditions are broken.

**Your User-Agent.** With the permission we assign a User-Agent, such as
`MyProject/1.0 (+https://example.com; P-2026-001)`. It names your project and contains
your permission number, so your traffic can be told apart and checked every month. Send it
exactly, on every request, and never put an email address in it: it is published. A
permission is listed as Pending until that User-Agent is seen in our traffic, then Active;
if it is not seen within 30 days, the permission ends.

**Please support the project.** Every reply that gives permission for commercial use, such
as ads, subscriptions, paid tiers, sponsorship or top-up links, also asks you to support
RoneAI. We recommend a donation through any of the ways on <https://arena.rone.dev/buckme>
(the older <https://arena.rone.dev/support> address leads to the same page). An app can read
the same links and wallets from `GET https://arena.rone.dev/api/buckme`. Support pays for the
hosting and the time that keep the API free for everyone. It is a recommendation, not a
condition: your permission never depends on it.

**If these terms are broken**, we may block the traffic or ask for the use to
stop or be removed. We usually write first.

**Free use stays** as described here. Before any limit for free use changes, it will
be announced on <https://arena.rone.dev/whats-new> with notice in advance.

**The source code is different.** These terms cover the hosted service. The code
in this repository is under the BSD 3-Clause licence in [LICENSE](LICENSE), and
that licence, not this document, says what you may do with the code itself,
including running your own copy.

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
