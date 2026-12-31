"""Old website addresses, kept as permanent redirects so links and search rankings carry over.

Website pages that moved, plus `/api/support`, which became `/api/buckme` with the support page.
"""
from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse

router = APIRouter(tags=["web"], include_in_schema=False)

# Posts of the former blog that only described a release: they continue on /whats-new.
_RETIRED_RELEASE_POSTS = frozenset(
    {
        "rone-arena-1-1-0-release-notes",
        "mlbb-api-web-v4-0-7-release-notes-4-0-6-to-4-0-8",
        "mlbb-api-web-v4-0-4-release-notes-3-2-3-4-0-4",
        "mlbb-api-web-v3-2-3-changelog-3-2-2-3-2-3",
        "mlbb-api-web-v3-2-2-changelog-v3-2-1-v3-2-2",
    }
)


def _moved(request: Request, path: str) -> RedirectResponse:
    query = request.url.query
    return RedirectResponse(url=f"{path}?{query}" if query else path, status_code=301)


# The support page moved to /buckme (Dec 2026); its data endpoint moved with it.
@router.get("/support")
def old_support(request: Request) -> RedirectResponse:
    return _moved(request, "/buckme")


@router.get("/support.md")
def old_support_markdown(request: Request) -> RedirectResponse:
    return _moved(request, "/buckme.md")


@router.get("/api/support")
def old_api_support(request: Request) -> RedirectResponse:
    # 308 keeps the method; clients that follow redirects get the same answer from /api/buckme.
    query = request.url.query
    return RedirectResponse(url=f"/api/buckme?{query}" if query else "/api/buckme", status_code=308)


# There were two public hosts until January 2027.
@router.get("/guides/choose-a-host")
def old_host_guide(request: Request) -> RedirectResponse:
    return _moved(request, "/guides/first-request")


@router.get("/guides/choose-a-host.md")
def old_host_guide_markdown(request: Request) -> RedirectResponse:
    return _moved(request, "/guides/first-request.md")


@router.get("/web")
def old_playground(request: Request) -> RedirectResponse:
    return _moved(request, "/docs")


@router.get("/web.md")
def old_playground_markdown(request: Request) -> RedirectResponse:
    return _moved(request, "/docs.md")


@router.get("/web/{rest:path}")
def old_playground_page(request: Request, rest: str) -> RedirectResponse:
    # Braces are part of endpoint page addresses ("{hero_identifier}"); keep them readable.
    # Joined with "+" after a fixed prefix, so the target stays on this site (CodeQL does not see that in an f-string).
    return _moved(request, "/docs/" + rest)


@router.get("/tools/standings")
def old_standings(request: Request) -> RedirectResponse:
    return _moved(request, "/esports/simulator")


@router.get("/tools/standings.md")
def old_standings_markdown(request: Request) -> RedirectResponse:
    return _moved(request, "/esports/simulator.md")


@router.get("/patch-notes")
def old_patch_notes(request: Request) -> RedirectResponse:
    return _moved(request, "/whats-new")


@router.get("/patch-notes.md")
def old_patch_notes_markdown(request: Request) -> RedirectResponse:
    return _moved(request, "/whats-new.md")


@router.get("/blog")
def old_blog(request: Request) -> RedirectResponse:
    return _moved(request, "/guides")


@router.get("/blog.md")
def old_blog_markdown(request: Request) -> RedirectResponse:
    return _moved(request, "/guides.md")


@router.get("/blog/{slug}")
def old_blog_post(request: Request, slug: str) -> RedirectResponse:
    suffix = ".md" if slug.endswith(".md") else ""
    name = slug.removesuffix(".md").lower()
    target = "/whats-new" if name in _RETIRED_RELEASE_POSTS else "/guides"
    return _moved(request, f"{target}{suffix}")
