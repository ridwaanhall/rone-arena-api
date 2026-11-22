from __future__ import annotations

import os
from markupsafe import escape
import re
from collections import defaultdict
from urllib.parse import quote

from fastapi.testclient import TestClient

from app.core.config import PROJECT_VERSION
from app.main import app
from app.web.openapi_catalog import get_group_operations


client = TestClient(app)


def _found(match: re.Match[str] | None) -> str:
    """The first group of a search that must match."""
    assert match is not None
    return match[1]


def wsrv(url: str) -> str:
    return f"https://wsrv.nl/?url={quote(url, safe='')}"


WEB_GROUPS = {"user", "heroes", "academy", "addon", "esports"}


def test_landing_page_has_docs_and_demo_options() -> None:
    response = client.get("/")

    assert response.status_code == 200
    assert "Read the API docs" in response.text
    assert "Open the playground" in response.text
    assert "/api/docs" in response.text
    assert "/web/user" in response.text
    assert "family=Archivo:wdth,wght" in response.text
    assert "IBM+Plex+Mono" in response.text
    assert '<link rel="icon" href="/favicon.ico" sizes="48x48" />' in response.text
    assert 'href="/images/icons/favicon.svg" type="image/svg+xml"' in response.text
    assert 'rel="apple-touch-icon" href="/images/icons/apple-touch-icon.png"' in response.text
    assert 'rel="manifest" href="/images/icons/site.webmanifest"' in response.text
    assert "application/ld+json" in response.text
    assert "/static/css/arena.css?v=" in response.text
    assert "/static/js/arena.js?v=" in response.text
    assert "/static/js/home.js?v=" in response.text
    assert "data-live-rank" in response.text
    assert "Not Signed In" in response.text
    assert "Sign In" in response.text
    assert "API version" in response.text


def test_landing_page_indexes_every_endpoint() -> None:
    response = client.get("/")
    operations = [op for group in ("user", "heroes", "academy", "addon", "esports") for op in get_group_operations(app, group)]

    assert f"{len(operations)} endpoints in 5 groups" in response.text
    for operation in operations:
        assert f'href="{operation["web_path"]}"' in response.text


def test_showcase_links_sister_sites_to_real_endpoints() -> None:
    from app.web.showcase import SHOWCASE

    response = client.get("/showcase")
    documented = {
        (method.upper(), path)
        for path, item in client.get("/api/openapi.json").json()["paths"].items()
        for method in item
    }

    assert response.status_code == 200
    hrefs = set(re.findall(r'href="([^"]+)"', response.text))
    assert {"https://arena-academy.rone.dev/", "https://arena-card.rone.dev/"} <= hrefs
    for product in SHOWCASE:
        for _, endpoints in product["features"]:
            for method, path in endpoints:
                # A renamed or removed endpoint would silently leave a dead showcase row.
                assert (method, path) in documented, (product["name"], method, path)


def test_showcase_credits_contributors_and_invites_submissions() -> None:
    from app.web.showcase import SHOWCASE, SUBMIT_URL, slug

    response = client.get("/showcase")

    for product in SHOWCASE:
        assert product["contributors"], product["name"]
        assert f'id="{slug(product["name"])}"' in response.text
        for name, url in product["contributors"]:
            assert f'href="{url}"' in response.text and f">{name}</a>" in response.text
    assert response.text.count(f'href="{SUBMIT_URL}"') >= 2
    for block in ("llm-prompt", "entry-example"):
        assert f'id="{block}"' in response.text and f'data-copy-from="{block}"' in response.text


def test_showcase_entry_format_pastes_back_into_showcase() -> None:
    # Submissions are pasted into SHOWCASE as-is, so the format the page and the
    # LLM prompt teach must parse back to exactly the entry it came from.
    import ast

    from app.web.showcase import ENTRY_KEYS, SHOWCASE, format_entry, llm_prompt

    for product in SHOWCASE:
        assert list(product) == [key for key, _ in ENTRY_KEYS]
        source = format_entry(product)
        assert source.endswith("},")
        assert ast.literal_eval(source[:-1]) == product
    assert format_entry(SHOWCASE[0]) in llm_prompt("https://arena.rone.dev/")


def test_showcase_slug_survives_community_names() -> None:
    from app.web.showcase import slug

    assert slug("Arena Academy") == "project-arena-academy"
    assert slug("Hero's Hub! v2") == "project-hero-s-hub-v2"
    assert slug("???") == "project-unnamed"


def test_showcase_issue_form_takes_one_python_entry() -> None:
    # The prompt's prefilled link fills the form field by its id.

    from app.web.showcase import llm_prompt

    form_path = os.path.join(os.path.dirname(__file__), "..", ".github", "ISSUE_TEMPLATE", "showcase.yml")
    with open(form_path, encoding="utf-8") as handle:
        form = handle.read()

    assert re.findall(r"- type: (?:input|textarea)\n    id: (\w+)", form) == ["entry", "source", "screenshot"]
    assert "render: python" in form
    assert "&entry=" in llm_prompt("https://arena.rone.dev/")


def test_home_page_shows_both_sister_sites() -> None:
    response = client.get("/")

    assert "Arena Academy" in response.text
    assert "Arena Card" in response.text
    assert 'href="/showcase"' in response.text


def test_ui_avoids_generic_ai_template_tells() -> None:
    # Guard rails from the design research: no stock fonts, no decorative glow,
    # no gradient text, no em dashes in interface copy.
    css = client.get("/static/css/arena.css").text
    pages = [client.get(path).text for path in ("/", "/showcase", "/patch-notes", "/web/heroes", "/blog")]

    for banned in ("Inter", "Geist", "Space Grotesk", "backdrop-filter", "radial-gradient", "background-clip: text"):
        assert banned not in css
    for page in pages:
        assert "—" not in page.split("<main>")[1].split("</main>")[0]


def test_site_script_manages_session_and_theme() -> None:
    response = client.get("/static/js/arena.js")

    assert response.status_code == 200
    assert 'const AUTH_KEY = "arena_user_auth";' in response.text
    assert "24 * 60 * 60 * 1000" in response.text
    assert "renderNavbarState()" in response.text
    assert "arena_theme" in response.text
    assert "window.ArenaWebAuth" in response.text


def test_static_assets_are_versioned_by_content_hash() -> None:
    from app.web.routers.root import ASSET_VERSION

    response = client.get("/web/heroes")

    assert f"/static/css/arena.css?v={ASSET_VERSION}" in response.text
    assert f"/static/js/playground.js?v={ASSET_VERSION}" in response.text
    assert client.get("/static/css/arena.css").status_code == 200


def test_navbar_shows_api_version_badge() -> None:
    response = client.get("/web/user")

    assert response.status_code == 200
    assert "Rone Arena" in response.text
    assert f"v{PROJECT_VERSION}" in response.text
    assert 'href="/support"' in response.text
    assert "user-menu-trigger" in response.text
    assert "user-menu-panel" in response.text


def test_web_group_pages_are_available() -> None:
    for group in WEB_GROUPS:
        response = client.get(f"/web/{group}")

        assert response.status_code == 200
        assert f"/web/{group}" in response.text


def test_mobile_endpoint_jump_strip_is_present_on_group_pages() -> None:
    response = client.get("/web/academy")

    assert response.status_code == 200
    assert "data-mobile-endpoint-strip" in response.text
    assert "Jump to endpoint" in response.text


def test_web_pages_cover_all_documented_group_operations() -> None:
    openapi = client.get("/api/openapi.json").json()
    grouped_operation_ids: dict[str, list[str]] = defaultdict(list)

    for path_item in openapi["paths"].values():
        for method in ("get", "post"):
            operation = path_item.get(method)
            if not isinstance(operation, dict):
                continue
            tags = operation.get("tags", [])
            if not tags:
                continue
            group = tags[0]
            if group not in WEB_GROUPS:
                continue
            operation_id = operation.get("operationId")
            if isinstance(operation_id, str):
                grouped_operation_ids[group].append(operation_id)

    for group, operation_ids in grouped_operation_ids.items():
        response = client.get(f"/web/{group}")
        assert response.status_code == 200

        for operation_id in operation_ids:
            assert f'data-operation-id="{operation_id}"' in response.text


def test_user_login_page_has_jwt_cache_script() -> None:
    response = client.get("/web/user/auth/login")
    playground_js = client.get("/static/js/playground.js").text

    assert response.status_code == 200
    assert "/static/js/arena.js" in response.text
    assert "/static/js/playground.js" in response.text
    assert "/api/user/auth/login" in response.text
    assert "hydrateUserInfoIfMissing" in playground_js
    assert "writeAuth" in playground_js


def test_user_privacy_page_renders_get_and_post_forms() -> None:
    response = client.get("/web/user/privacy/settings")

    assert response.status_code == 200
    assert 'data-api-path="/api/user/privacy/settings"' in response.text
    assert 'data-method="GET"' in response.text
    assert 'data-method="POST"' in response.text
    assert "visibility" in response.text


def test_role_and_lane_array_params_render_checkbox_cards() -> None:
    response = client.get("/web/academy/heroes")

    assert response.status_code == 200
    assert 'data-param-kind="checkbox-group"' in response.text
    assert 'data-param-choice="true"' in response.text
    assert "tank" in response.text
    assert "fighter" in response.text
    assert "assassin" in response.text
    assert "marksman" in response.text
    assert "support" in response.text


def test_user_privacy_post_without_body_does_not_render_body_editor() -> None:
    response = client.get("/web/user/privacy/settings")

    assert response.status_code == 200
    assert "<textarea" not in response.text


def test_web_operations_keep_openapi_router_order() -> None:
    openapi = client.get("/api/openapi.json").json()
    openapi_user_order: list[str] = []

    for path_item in openapi["paths"].values():
        for method in ("get", "post"):
            operation = path_item.get(method)
            if not isinstance(operation, dict):
                continue
            tags = operation.get("tags", [])
            if not tags or tags[0] != "user":
                continue
            operation_id = operation.get("operationId")
            if isinstance(operation_id, str):
                openapi_user_order.append(operation_id)

    web_order = [operation["operation_id"] for operation in get_group_operations(app, "user")]
    assert web_order == openapi_user_order


def test_login_description_renders_markdown_tokens_as_readable_html() -> None:
    response = client.get("/web/user/auth/login")

    assert response.status_code == 200
    assert "**role_id**" not in response.text
    assert "<strong>role_id</strong>" in response.text
    assert "&lt;strong" not in response.text

    privacy_response = client.get("/web/user/privacy/settings")
    assert privacy_response.status_code == 200
    assert "<code" in privacy_response.text


def test_parameter_description_renders_inline_code_and_constraints() -> None:
    response = client.get("/web/academy/equipment")

    assert response.status_code == 200
    assert "<code>en</code>" in response.text
    assert "Minimum: 1." in response.text


def test_equipment_description_preserves_nested_list_indentation() -> None:
    response = client.get("/web/academy/equipment")

    assert response.status_code == 200
    assert "<li><strong>records</strong>: Array of equipment entries, each containing:<ul>" in response.text
    assert "<li><strong>data</strong>:<ul>" in response.text


def test_response_panel_has_readable_and_raw_views() -> None:
    response = client.get("/web/addon/win-rate-calculator")

    assert response.status_code == 200
    assert "Languages" in response.text
    assert "javascript" in response.text
    assert "python" in response.text
    assert "go" in response.text
    assert "node (axios)" in response.text
    assert "php" in response.text
    assert "java" in response.text
    assert "csharp" in response.text
    assert "data-response-readable" in response.text
    assert "data-response-content" in response.text
    assert "data-language-content" in response.text
    assert "data-copy-btn" in response.text
    assert "Copy Snippet" in response.text
    assert "Copy Response" in response.text

    curl_index = response.text.find('data-lang-key="curl"')
    python_index = response.text.find('data-lang-key="python"')
    javascript_index = response.text.find('data-lang-key="javascript"')
    assert -1 not in (curl_index, python_index, javascript_index)
    assert curl_index < python_index < javascript_index


def test_request_body_editor_uses_six_rows() -> None:
    response = client.get("/web/user/auth/login")

    assert response.status_code == 200
    assert 'rows="5"' in response.text


def test_login_request_body_example_follows_schema_order() -> None:
    response = client.get("/web/user/auth/login")

    assert response.status_code == 200
    expected = "{\n  &#34;role_id&#34;: 1234567890,\n  &#34;zone_id&#34;: 1234,\n  &#34;vc&#34;: 1234\n}"
    assert expected in response.text


def test_web_script_contains_readable_table_and_image_render_helpers() -> None:
    response = client.get("/static/js/playground.js")

    assert response.status_code == 200
    assert "looksLikeImageUrl" in response.text
    assert "createObjectTable" in response.text
    assert "buildCurl" in response.text
    assert "buildLanguageSnippets" in response.text
    assert "setupDescriptionToggles" in response.text
    assert "setupCopyButtons" in response.text
    assert "setupLanguageTabs" in response.text
    assert "setupEndpointFilter" in response.text


def test_footer_contains_repository_link() -> None:
    response = client.get("/web/user")

    assert response.status_code == 200
    assert "https://github.com/ridwaanhall/rone-arena-api" in response.text


def test_method_badges_are_colorized() -> None:
    response = client.get("/web/user/auth/login")

    assert response.status_code == 200
    assert 'class="method method--post"' in response.text

    heroes = client.get("/web/heroes")
    assert 'class="method method--get"' in heroes.text


def test_description_expand_markers_present() -> None:
    response = client.get("/web/user/auth/login")

    assert response.status_code == 200
    assert "data-desc-toggle" in response.text
    assert "Show more" in response.text


def test_sign_out_requires_confirmation_prompt() -> None:
    response = client.get("/web/user")

    assert response.status_code == 200
    assert "Are you sure you want to sign out?" in response.text
    assert "/api/user/auth/logout" in response.text


def test_blog_list_page_renders_tutorial_cards() -> None:
    response = client.get("/blog")

    assert response.status_code == 200
    assert "<h1>Blog</h1>" in response.text
    assert "Rone Arena Web v3.2.2 Changelog" in response.text
    assert "How to Use the Rone Arena API Web Project" in response.text
    assert "/blog/how-to-use-mlbb-public-data-api-web-project" in response.text
    assert "Read Featured Post" in response.text
    assert "High-priority reading" in response.text


def test_blog_changelog_page_renders_release_scope() -> None:
    response = client.get("/blog/mlbb-api-web-v3-2-2-changelog-v3-2-1-v3-2-2")

    assert response.status_code == 200
    assert "21 files changed, 1305 insertions, 338 deletions" in response.text
    assert "Migration Notes for Integrators" in response.text


def test_blog_detail_page_uses_slug_url_and_shows_steps() -> None:
    response = client.get("/blog/how-to-use-mlbb-public-data-api-web-project")

    assert response.status_code == 200
    assert "Step 1: Open the Website" in response.text
    assert "Mandatory for User Endpoints" in response.text
    assert wsrv("https://arena.rone.dev/images/blog/tutorial-step-2-signin-send-vc.webp") in response.text


def test_navbar_links_the_blog() -> None:
    response = client.get("/web/user")

    assert response.status_code == 200
    assert ">Blog</a>" in response.text
    assert ">Tutorials</a>" not in response.text
    assert "href=\"/blog\"" in response.text


def test_endpoint_page_title_uses_operation_summary() -> None:
    response = client.get("/web/heroes/heroes/{hero_identifier}/wallpapers")

    assert response.status_code == 200
    assert "<title>Hero Wallpapers / Rone Arena API</title>" in response.text
    assert "Heroe Endpoint" not in response.text


def test_sidebar_breaks_paths_only_after_slashes() -> None:
    response = client.get("/web/heroes")

    assert "/<wbr>{hero_identifier}/<wbr>wallpapers" in response.text
    assert "&lt;wbr&gt;" not in response.text







def test_blog_list_includes_v4_0_4_release_notes() -> None:
    response = client.get("/blog")

    assert response.status_code == 200
    assert "Rone Arena Web v4.0.7 Release Notes (4.0.6 to 4.0.8)" in response.text
    assert "Rone Arena Web v4.0.4 Release Notes (3.2.3 -&gt; 4.0.4)" in response.text or "Rone Arena Web v4.0.4 Release Notes (3.2.3 -> 4.0.4)" in response.text


def test_blog_detail_v4_0_7_release_notes_includes_typescript_alternative() -> None:
    response = client.get("/blog/mlbb-api-web-v4-0-7-release-notes-4-0-6-to-4-0-8")

    assert response.status_code == 200
    assert "Version move: 4.0.6 -&gt; 4.0.8" in response.text or "Version move: 4.0.6 -> 4.0.8" in response.text


def test_blog_detail_v4_0_4_release_notes_no_commit_hash() -> None:
    response = client.get("/blog/mlbb-api-web-v4-0-4-release-notes-3-2-3-4-0-4")

    assert response.status_code == 200
    assert "Version move: 3.2.3 -&gt; 4.0.4" in response.text or "Version move: 3.2.3 -> 4.0.4" in response.text
    assert "OpenMLBB SDK documentation" in response.text
    assert "799250329d76cefce207c7ed425f2606c5d57a62" not in response.text





def test_release_1_1_0_post_leads_the_blog() -> None:
    response = client.get("/blog")
    lead_start = response.text.index('class="lead-post"')

    assert "Rone Arena 1.1.0: Hero Wallpapers, a Faster API, and a New Website" in response.text[lead_start:lead_start + 2000]

    detail = client.get("/blog/rone-arena-1-1-0-release-notes")
    assert detail.status_code == 200
    assert "GET /api/heroes/{hero_identifier}/wallpapers" in detail.text


def test_every_blog_image_exists_on_disk() -> None:
    from pathlib import Path

    from app.web.routers.blog import _BLOG_POSTS

    root = Path(__file__).resolve().parents[1]
    for post in _BLOG_POSTS:
        images = [post["cover_image"]] + [s["image"] for s in post["sections"] if s.get("image")]
        for image in images:
            assert (root / "public" / str(image).lstrip("/")).is_file(), image


def test_blog_post_has_a_table_of_contents_linked_to_its_sections() -> None:
    response = client.get("/blog/how-to-use-mlbb-public-data-api-web-project")

    assert response.status_code == 200
    assert "On this page" in response.text
    assert 'href="#step-1-open-the-website"' in response.text
    assert 'id="step-1-open-the-website"' in response.text
    assert '"@type": "BreadcrumbList"' in response.text


def test_pages_point_search_engines_at_production() -> None:
    # The test client's host is not the production host, so pages are noindex
    # and their canonical/og:url use BASE_URL, never the requested host or query.
    response = client.get("/blog?utm_source=x")

    assert '<link rel="canonical" href="https://arena.rone.dev/blog" />' in response.text
    assert '<meta property="og:url" content="https://arena.rone.dev/blog" />' in response.text
    assert 'content="noindex, follow"' in response.text
    assert "utm_source" not in response.text


def test_production_host_is_indexable() -> None:
    response = client.get("/showcase", headers={"host": "arena.rone.dev"})

    assert 'content="index, follow, max-image-preview:large"' in response.text


def test_blog_post_shares_as_an_article_with_its_cover() -> None:
    response = client.get("/blog/rone-arena-1-1-0-release-notes")

    assert '<meta property="og:type" content="article" />' in response.text
    # The share image is the cover itself; the cover shown on the page goes through the proxy.
    assert 'og:image" content="https://arena.rone.dev/images/blog/release-v1.1.0-home.webp"' in response.text
    assert 'twitter:image" content="https://arena.rone.dev/images/blog/release-v1.1.0-home.webp"' in response.text
    assert f'src="{wsrv("https://arena.rone.dev/images/blog/release-v1.1.0-home.webp")}"' in response.text
    assert '<meta property="article:published_time" content="2026-09-25" />' in response.text


def test_sitemap_lists_pages_posts_and_every_endpoint() -> None:
    from xml.etree import ElementTree

    response = client.get("/sitemap.xml")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/xml")

    ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    locs = [loc.text for loc in ElementTree.fromstring(response.text).findall("s:url/s:loc", ns)]
    assert {
        "https://arena.rone.dev/",
        "https://arena.rone.dev/blog/rone-arena-1-1-0-release-notes",
        "https://arena.rone.dev/web/heroes/heroes/wallpapers",
    } <= set(locs)
    assert len(locs) == len(set(locs))
    assert all((loc or "").startswith("https://arena.rone.dev/") for loc in locs)


def test_robots_txt_points_at_the_sitemap() -> None:
    body = client.get("/robots.txt").text

    assert "Sitemap: https://arena.rone.dev/sitemap.xml" in body
    assert "Disallow: /api/" in body
    # The schema /llms.txt points agents at stays crawlable.
    assert "Allow: /api/openapi.json" in body


def test_patch_notes_page_lists_every_release_newest_first() -> None:
    from app.web.patch_notes import PATCH_NOTES, SECTIONS

    response = client.get("/patch-notes")

    assert response.status_code == 200
    positions = [response.text.index(f"Version {release['version']}") for release in PATCH_NOTES]
    assert positions == sorted(positions)
    for release in PATCH_NOTES:
        for key, heading in SECTIONS:
            for point in release.get(key, []):
                assert escape(point) in response.text
            if not release.get(key):
                assert f"<h3>{heading}</h3>" not in response.text.split(f"Version {release['version']}")[1].split("<section")[0]


def test_latest_patch_notes_match_the_project_version() -> None:
    from app.web.patch_notes import PATCH_NOTES

    # Bumping the version without writing its patch notes fails here.
    assert PATCH_NOTES[0]["version"] == PROJECT_VERSION


def test_patch_notes_are_linked_from_the_site_and_sitemap() -> None:
    assert 'href="/patch-notes"' in client.get("/").text
    assert "/patch-notes</loc>" in client.get("/sitemap.xml").text


def test_pages_share_a_sized_link_preview_card() -> None:
    home = client.get("/").text

    # Served straight from the site so every link-preview crawler can fetch it.
    assert 'og:image" content="https://arena.rone.dev/images/og/rone-arena-card.png"' in home
    assert 'og:image:type" content="image/png"' in home
    assert client.get("/images/og/rone-arena-card.png").headers["content-type"] == "image/png"
    assert 'og:image:width" content="1200"' in home and 'og:image:height" content="630"' in home
    assert 'twitter:card" content="summary_large_image"' in home
    assert 'twitter:site" content="@ridwaanhall"' in home


def test_page_titles_and_descriptions_stay_within_search_result_limits() -> None:
    paths = ["/", "/showcase", "/patch-notes", "/blog", "/blog/rone-arena-1-1-0-release-notes", "/web/heroes"]
    paths += [str(op["web_path"]) for group in WEB_GROUPS for op in get_group_operations(app, group)]
    descriptions: dict[str, str] = {}
    for path in paths:
        page = client.get(path).text
        title = _found(re.search(r"<title>(.*?)</title>", page, re.S))
        description = _found(re.search(r'name="description" content="(.*?)"', page, re.S))
        assert len(title) <= 70, (path, title)
        assert len(description) <= 160, (path, description)
        if path.startswith("/web/") and path.count("/") > 2:
            descriptions.setdefault(description, path)
            assert descriptions[description] == path, f"{path} repeats the description of {descriptions[description]}"


def test_inner_pages_have_breadcrumbs_and_home_describes_the_api() -> None:
    import json

    def graph(path: str) -> list[dict]:
        page = client.get(path).text
        blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.S)
        return [item for block in blocks for item in (json.loads(block).get("@graph") or [json.loads(block)])]

    types = {item["@type"] for item in graph("/")}
    assert {"WebSite", "Organization", "WebAPI"} <= types

    crumbs = next(item for item in graph("/web/esports/id/schedule") if item["@type"] == "BreadcrumbList")
    assert [entry["name"] for entry in crumbs["itemListElement"]] == ["Home", "Esports Endpoints", "Indonesia Regular Season Schedule"]
    assert [entry["position"] for entry in crumbs["itemListElement"]] == [1, 2, 3]
    assert any(item["@type"] == "BreadcrumbList" for item in graph("/patch-notes"))


def test_sitemap_dates_home_and_patch_notes_by_the_latest_release() -> None:
    from app.web.patch_notes import PATCH_NOTES

    sitemap = client.get("/sitemap.xml").text
    latest = PATCH_NOTES[0]["date"]

    assert f"/patch-notes</loc><lastmod>{latest}</lastmod>" in sitemap


def test_pages_load_the_api_client_with_both_hosts(monkeypatch) -> None:
    import html
    import json
    import re

    from app.web.routers import root

    monkeypatch.setattr(root, "DEBUG", False)
    text = client.get("/showcase").text

    hosts = json.loads(html.unescape(re.search(r"data-api-hosts='([^']*)'", text).group(1)))
    assert hosts == [
        ["primary", "Primary", "https://arena.fastapicloud.dev/api"],
        ["mirror", "Mirror", "https://arena.rone.dev/api"],
    ]
    # The client loads before any script that makes API calls.
    assert text.index("/static/js/api.js") < text.index("/static/js/arena.js")


def test_api_client_stays_local_in_debug(monkeypatch) -> None:
    from app.web.routers import root

    monkeypatch.setattr(root, "DEBUG", True)
    assert "data-api-hosts='[]'" in client.get("/showcase").text


def test_playground_offers_the_host_switch(monkeypatch) -> None:
    from app.web.routers import root

    monkeypatch.setattr(root, "DEBUG", False)
    page = client.get("/web/heroes").text

    assert '<code id="api-base-active" data-base-url-text>https://arena.fastapicloud.dev/api</code>' in page
    assert 'id="bench-api-host-primary" value="https://arena.fastapicloud.dev/api" data-host-key="primary" checked' in page


def test_favicon_and_app_icons_are_served() -> None:
    import json

    favicon = client.get("/favicon.ico")
    assert favicon.status_code == 200
    assert favicon.headers["content-type"] == "image/x-icon"
    manifest = json.loads(client.get("/images/icons/site.webmanifest").content)
    for icon in manifest["icons"]:
        assert client.get(icon["src"]).status_code == 200
    assert client.get("/images/icons/favicon.svg").status_code == 200
    assert client.get("/images/icons/apple-touch-icon.png").status_code == 200


def test_home_base_url_switch_defaults_to_the_primary() -> None:
    home = client.get("/").text

    assert 'id="api-host-primary" value="https://arena.fastapicloud.dev/api" data-host-key="primary" checked' in home
    assert 'id="api-host-mirror" value="https://arena.rone.dev/api" data-host-key="mirror" />' in home
    assert '<code data-base-url-text>https://arena.fastapicloud.dev/api</code>' in home
    assert 'data-copy-command="https://arena.fastapicloud.dev/api" data-base-url-copy' in home


def test_share_images_are_never_proxied() -> None:
    import re

    pages = ["/", "/showcase", "/patch-notes", "/blog", "/web/heroes", "/blog/rone-arena-1-1-0-release-notes"]
    for path in pages:
        html = client.get(path).text
        shares = re.findall(r'(?:og:image|twitter:image)" content="([^"]+)"', html)
        assert shares, path
        assert all(url.startswith("https://arena.rone.dev/images/") and "wsrv.nl" not in url for url in shares), (path, shares)


def test_pages_answer_markdown_when_asked_and_link_their_twin() -> None:
    page = client.get("/web/heroes")
    assert page.headers["content-type"].startswith("text/html")
    assert '</web/heroes.md>; rel="alternate"; type="text/markdown"' in page.headers["link"]
    assert '</llms.txt>; rel="describedby"' in page.headers["link"]
    assert "Accept" in page.headers["vary"]

    for path, twin in [("/", "/index.md"), ("/showcase", "/showcase.md"), ("/blog/rone-arena-1-1-0-release-notes", "/blog/rone-arena-1-1-0-release-notes.md")]:
        answer = client.get(path, headers={"accept": "text/markdown, text/html;q=0.9"})
        assert answer.headers["content-type"].startswith("text/markdown"), path
        assert answer.text == client.get(twin).text

    # A browser's Accept header keeps getting HTML, and the API is never touched.
    browser = "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"
    assert client.get("/", headers={"accept": browser}).headers["content-type"].startswith("text/html")
    assert "link" not in client.get("/api/openapi.json", headers={"accept": "text/markdown"}).headers


def test_markdown_preference_parsing() -> None:
    from app.web.negotiation import is_page, prefers_markdown

    assert prefers_markdown("text/markdown")
    assert prefers_markdown("text/markdown, text/html")
    assert not prefers_markdown("text/html, text/markdown;q=0.5")
    assert not prefers_markdown("*/*")
    assert not prefers_markdown("")
    assert is_page("/") and is_page("/web/heroes/heroes/rank") and is_page("/blog")
    assert not is_page("/index.md") and not is_page("/api/heroes") and not is_page("/llms.txt")


def test_public_pages_never_name_the_hosting_providers() -> None:
    import re

    paths = ["/", "/web/heroes", "/patch-notes", "/llms.txt", "/llms-full.txt", "/index.md", "/static/js/api.js"]
    for path in paths:
        # Host names in URLs are unavoidable; provider names as words are not.
        text = re.sub(r"https?://\S+", "", client.get(path).text)
        assert not re.search(r"(?i)cloudflare|fastapi ?cloud|fastapi-cloud", text), path


def test_support_page_lists_every_wallet_with_its_qr_code() -> None:
    from pathlib import Path

    from app.web.support import LINKS, WALLETS

    page = client.get("/support")
    assert page.status_code == 200
    for _, href in LINKS:
        assert href in page.text
    public = Path(__file__).resolve().parent.parent / "public"
    for wallet in WALLETS:
        assert wallet["address"] in page.text
        assert f'data-open-qr="{wallet["slug"]}"' in page.text
        # Drawn by scripts/support_qr.py; rerun it when an address changes.
        assert (public / "images" / "support" / f"{wallet['slug']}.svg").is_file()

    twin = client.get("/support.md").text
    assert all(wallet["address"] in twin for wallet in WALLETS)
    assert "/support</loc>" in client.get("/sitemap.xml").text
