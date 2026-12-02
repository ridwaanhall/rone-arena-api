# Hosted API Terms of Service

These are the service terms for calling the hosted API at `arena.rone.dev` and
its second host, `arena.fastapicloud.dev`, which runs the same code.
They are separate from the source-code licence in [LICENSE](LICENSE), which
governs the code rather than the service.

Site-wide terms are at <https://rone.dev/terms>. Where this document is more
specific about the hosted API, it governs.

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
answered with HTTP 429 before it reaches the API: wait a few seconds and send it
again, one request at a time. The limit may change; this section will say so.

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

## Commercial use

Commercial use of the hosted API is **allowed** at no charge, under three
conditions:

1. Stay within the rate limit above.
2. Show the credit above.
3. Follow the acceptable use rules above.

If you need more than the rate limit allows, or a product that cannot tolerate
the endpoint being unavailable, write to <hello@rone.dev> first so we know what
load to expect.

**Plans for 2027.** Paid plans with higher limits are planned for 2027. The free
use described here stays. Before any limit for free use changes, it will be
announced on <https://arena.rone.dev/whats-new> with notice in advance.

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
