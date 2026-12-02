"""`/llms.txt`, `/llms-full.txt` and the `.md` twin of every web page (see `app/web/llms.py`)."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import PlainTextResponse, Response

from app.web import llms
from app.web.guides import find_guide
from app.web.openapi_catalog import WEB_GROUPS, get_group_operations
from app.web.page_cache import page_cached
from app.web.routers.root import LEAGUES, _normalize_path, absolute_url

router = APIRouter(tags=["web"])


def _markdown(body: str, html_path: str) -> Response:
    # The canonical Link header keeps search engines on the HTML page.
    return Response(
        content=body,
        media_type="text/markdown; charset=utf-8",
        headers={"Link": f'<{absolute_url(html_path)}>; rel="canonical"'},
    )


@router.get(path="/llms.txt", include_in_schema=False, name="web.llms_txt")
@page_cached
def llms_txt(request: Request) -> PlainTextResponse:
    return PlainTextResponse(llms.llms_txt(request.app))


@router.get(path="/llms-full.txt", include_in_schema=False, name="web.llms_full_txt")
@page_cached
def llms_full_txt(request: Request) -> PlainTextResponse:
    return PlainTextResponse(llms.llms_full_txt(request.app))


@router.get(path="/index.md", include_in_schema=False)
@page_cached
def home_md(request: Request) -> Response:
    return _markdown(llms.home_markdown(request.app), "/")


@router.get(path="/docs.md", include_in_schema=False)
@page_cached
def docs_md(request: Request) -> Response:
    return _markdown(llms.docs_markdown(request.app), "/docs")


@router.get(path="/esports.md", include_in_schema=False)
@page_cached
def esports_md(request: Request) -> Response:
    return _markdown(llms.esports_markdown(), "/esports")


@router.get(path="/esports/simulator.md", include_in_schema=False)
@page_cached
def standings_md(request: Request) -> Response:
    return _markdown(llms.standings_markdown(), "/esports/simulator")


@router.get(path="/esports/{league}.md", include_in_schema=False)
@page_cached
def league_md(request: Request, league: str) -> Response:
    if league not in LEAGUES:
        raise HTTPException(status_code=404, detail="League not found")
    return _markdown(llms.league_markdown(league), f"/esports/{league}")


@router.get(path="/showcase.md", include_in_schema=False)
@page_cached
def showcase_md(request: Request) -> Response:
    return _markdown(llms.showcase_markdown(), "/showcase")


@router.get(path="/permissions.md", include_in_schema=False)
@page_cached
def permissions_md(request: Request) -> Response:
    return _markdown(llms.permissions_markdown(), "/permissions")


@router.get(path="/whats-new.md", include_in_schema=False)
@page_cached
def whats_new_md(request: Request) -> Response:
    return _markdown(llms.whats_new_markdown(), "/whats-new")


@router.get(path="/support.md", include_in_schema=False)
@page_cached
def support_md(request: Request) -> Response:
    return _markdown(llms.support_markdown(), "/support")


@router.get(path="/guides.md", include_in_schema=False)
@page_cached
def guides_md(request: Request) -> Response:
    return _markdown(llms.guides_markdown(), "/guides")


@router.get(path="/guides/{slug}.md", include_in_schema=False)
@page_cached
def guide_md(request: Request, slug: str) -> Response:
    guide = find_guide(slug)
    if guide is None:
        raise HTTPException(status_code=404, detail="Guide not found")
    return _markdown(llms.guide_markdown(guide), f"/guides/{slug}")


@router.get(path="/docs/{group}.md", include_in_schema=False)
@page_cached
def web_group_md(request: Request, group: str) -> Response:
    if group not in WEB_GROUPS:
        raise HTTPException(status_code=404, detail="Web group not found")
    return _markdown(llms.group_markdown(request.app, group), f"/docs/{group}")


@router.get(path="/docs/{group}/{endpoint_path:path}.md", include_in_schema=False)
@page_cached
def web_endpoint_md(request: Request, group: str, endpoint_path: str) -> Response:
    if group not in WEB_GROUPS:
        raise HTTPException(status_code=404, detail="Web group not found")
    web_path = _normalize_path(f"/docs/{group}/{endpoint_path}")
    for operation in get_group_operations(request.app, group):
        if _normalize_path(str(operation["web_path"])) == web_path:
            return _markdown(llms.endpoint_markdown(group, operation), web_path)
    raise HTTPException(status_code=404, detail="Web endpoint not found")
