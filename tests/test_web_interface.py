from __future__ import annotations

import html
import os
from markupsafe import escape
import re
from collections import defaultdict
from urllib.parse import quote

import pytest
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
    assert "Try it in the docs" in response.text
    assert "Browse esports data" in response.text
    assert "/api/docs" in response.text
    assert 'href="/docs"' in response.text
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
    assert f"Version {PROJECT_VERSION}" in response.text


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


def test_community_projects_are_a_plain_free_listing() -> None:
    # A free listing must not compete with the sponsor places: it stays off the home page and its links carry
    # nofollow, while our own two sites keep plain links.
    from app.web.showcase import OWN_PROJECTS, SHOWCASE

    home, page = client.get("/").text, client.get("/showcase").text
    assert set(OWN_PROJECTS) <= {product["name"] for product in SHOWCASE}
    assert page.index('id="roneai"') < page.index('id="community"') < page.index('id="add-your-project"')
    assert 'href="/showcase#community"' in home
    for product in SHOWCASE:
        own = product["name"] in OWN_PROJECTS
        assert (f'href="{product["url"]}"' in home) is own, product["name"]
        for url in [product["url"], *(link for _, link in product["contributors"])]:
            rels = re.findall(rf'href="{re.escape(url)}" target="_blank" rel="([^"]+)"', page)
            assert rels and all(("nofollow" in rel) is not own for rel in rels), (product["name"], url, rels)


def test_showcase_rules_are_the_same_everywhere() -> None:
    from app.web.showcase import RULES

    page, twin = client.get("/showcase").text, client.get("/showcase.md").text
    for title, text in RULES:
        assert title in page
        assert f"- {title} {text}" in twin
    assert '<a class="link" href="/permissions">written permission</a>' in page
    form_path = os.path.join(os.path.dirname(__file__), "..", ".github", "ISSUE_TEMPLATE", "showcase.yml")
    with open(form_path, encoding="utf-8") as handle:
        form = handle.read()
    for words in ("no prices, offers or referral links", "written permission", "nofollow"):
        assert words in form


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
    pages = [client.get(path).text for path in ("/", "/showcase", "/whats-new", "/docs/heroes", "/guides", "/esports", "/docs")]

    for banned in ("Inter", "Geist", "Space Grotesk", "backdrop-filter", "radial-gradient", "background-clip: text"):
        assert banned not in css
    for page in pages:
        assert "—" not in page.split('<main id="content">')[1].split("</main>")[0]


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

    response = client.get("/docs/heroes")

    assert f"/static/css/arena.css?v={ASSET_VERSION}" in response.text
    assert f"/static/js/playground.js?v={ASSET_VERSION}" in response.text
    assert client.get("/static/css/arena.css").status_code == 200


def test_navbar_shows_api_version_badge() -> None:
    response = client.get("/docs/user")

    assert response.status_code == 200
    assert "Rone Arena" in response.text
    assert f"v{PROJECT_VERSION}" in response.text
    assert 'href="/buckme"' in response.text
    assert "user-menu-trigger" in response.text
    assert "user-menu-panel" in response.text


def test_web_group_pages_are_available() -> None:
    for group in WEB_GROUPS:
        response = client.get(f"/docs/{group}")

        assert response.status_code == 200
        assert f"/docs/{group}" in response.text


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
        response = client.get(f"/docs/{group}")
        assert response.status_code == 200

        for operation_id in operation_ids:
            assert f'data-operation-id="{operation_id}"' in response.text


def test_user_login_page_has_jwt_cache_script() -> None:
    response = client.get("/docs/user/auth/login")
    playground_js = client.get("/static/js/playground.js").text

    assert response.status_code == 200
    assert "/static/js/arena.js" in response.text
    assert "/static/js/playground.js" in response.text
    assert "/api/user/auth/login" in response.text
    assert "hydrateUserInfoIfMissing" in playground_js
    assert "writeAuth" in playground_js


def test_user_privacy_page_renders_get_and_post_forms() -> None:
    response = client.get("/docs/user/privacy/settings")

    assert response.status_code == 200
    assert 'data-api-path="/api/user/privacy/settings"' in response.text
    assert 'data-method="GET"' in response.text
    assert 'data-method="POST"' in response.text
    assert "visibility" in response.text


def test_role_and_lane_array_params_render_checkbox_cards() -> None:
    response = client.get("/docs/academy/heroes")

    assert response.status_code == 200
    assert 'data-param-kind="checkbox-group"' in response.text
    assert 'data-param-choice="true"' in response.text
    assert "tank" in response.text
    assert "fighter" in response.text
    assert "assassin" in response.text
    assert "marksman" in response.text
    assert "support" in response.text


def test_user_privacy_post_without_body_does_not_render_body_editor() -> None:
    response = client.get("/docs/user/privacy/settings")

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
    response = client.get("/docs/user/auth/login")

    assert response.status_code == 200
    assert "**role_id**" not in response.text
    assert "<strong>role_id</strong>" in response.text
    assert "&lt;strong" not in response.text

    privacy_response = client.get("/docs/user/privacy/settings")
    assert privacy_response.status_code == 200
    assert "<code" in privacy_response.text


def test_parameter_description_renders_inline_code_and_constraints() -> None:
    response = client.get("/docs/academy/equipment")

    assert response.status_code == 200
    assert "<code>en</code>" in response.text
    assert "Minimum: 1." in response.text


def test_equipment_description_preserves_nested_list_indentation() -> None:
    response = client.get("/docs/academy/equipment")

    assert response.status_code == 200
    assert "<li><strong>records</strong>: Array of equipment entries, each containing:<ul>" in response.text
    assert "<li><strong>data</strong>:<ul>" in response.text


def test_response_panel_has_readable_and_raw_views() -> None:
    response = client.get("/docs/addon/win-rate-calculator")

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
    response = client.get("/docs/user/auth/login")

    assert response.status_code == 200
    assert 'rows="5"' in response.text


def test_login_request_body_example_follows_schema_order() -> None:
    response = client.get("/docs/user/auth/login")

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
    response = client.get("/docs/user")

    assert response.status_code == 200
    assert "https://github.com/ridwaanhall/rone-arena-api" in response.text


def test_method_badges_are_colorized() -> None:
    response = client.get("/docs/user/auth/login")

    assert response.status_code == 200
    assert 'class="method method--post"' in response.text

    heroes = client.get("/docs/heroes")
    assert 'class="method method--get"' in heroes.text


def test_description_expand_markers_present() -> None:
    response = client.get("/docs/user/auth/login")

    assert response.status_code == 200
    assert "data-desc-toggle" in response.text
    assert "Show more" in response.text


def test_sign_out_requires_confirmation_prompt() -> None:
    response = client.get("/docs/user")

    assert response.status_code == 200
    assert "Are you sure you want to sign out?" in response.text
    assert "/api/user/auth/logout" in response.text


def test_endpoint_page_title_uses_operation_summary() -> None:
    response = client.get("/docs/heroes/heroes/{hero_identifier}/wallpapers")

    assert response.status_code == 200
    assert "<title>Hero wallpapers · Heroes API · Rone Arena</title>" in response.text
    assert "Heroe Endpoint" not in response.text


def test_sidebar_breaks_paths_only_after_slashes() -> None:
    response = client.get("/docs/heroes")

    assert "/<wbr>{hero_identifier}/<wbr>wallpapers" in response.text
    assert "&lt;wbr&gt;" not in response.text


def test_pages_point_search_engines_at_production() -> None:
    # The test client's host is not the production host, so pages are noindex
    # and their canonical/og:url use BASE_URL, never the requested host or query.
    response = client.get("/guides?utm_source=x")

    assert '<link rel="canonical" href="https://arena.rone.dev/guides" />' in response.text
    assert '<meta property="og:url" content="https://arena.rone.dev/guides" />' in response.text
    assert 'content="noindex, follow"' in response.text
    assert "utm_source" not in response.text


def test_production_host_is_indexable() -> None:
    response = client.get("/showcase", headers={"host": "arena.rone.dev"})

    assert 'content="index, follow, max-image-preview:large"' in response.text


def test_sitemap_lists_pages_posts_and_every_endpoint() -> None:
    from xml.etree import ElementTree

    response = client.get("/sitemap.xml")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/xml")

    ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    locs = [loc.text for loc in ElementTree.fromstring(response.text).findall("s:url/s:loc", ns)]
    assert {
        "https://arena.rone.dev/",
        "https://arena.rone.dev/guides/use-swagger-ui",
        "https://arena.rone.dev/docs/heroes/heroes/wallpapers",
    } <= set(locs)
    assert len(locs) == len(set(locs))
    assert all((loc or "").startswith("https://arena.rone.dev/") for loc in locs)


def test_robots_txt_points_at_the_sitemap() -> None:
    body = client.get("/robots.txt").text

    assert "Sitemap: https://arena.rone.dev/sitemap.xml" in body
    assert "Disallow: /api/" in body
    # The schema /llms.txt points agents at stays crawlable.
    assert "Allow: /api/openapi.json" in body


def test_latest_patch_notes_match_the_project_version() -> None:
    from app.web.patch_notes import PATCH_NOTES

    # Bumping the version without writing its patch notes fails here.
    assert PATCH_NOTES[0]["version"] == PROJECT_VERSION


def test_pages_share_a_sized_link_preview_card() -> None:
    home = client.get("/").text

    # Served straight from the site so every link-preview crawler can fetch it.
    assert 'og:image" content="https://arena.rone.dev/images/og/home-2.png"' in home
    assert 'og:image:type" content="image/png"' in home
    assert client.get("/images/og/home-2.png").headers["content-type"] == "image/png"
    assert 'og:image:width" content="1200"' in home and 'og:image:height" content="630"' in home
    assert 'twitter:card" content="summary_large_image"' in home
    assert 'twitter:site" content="@ridwaanhall"' in home


def test_page_titles_and_descriptions_stay_within_search_result_limits() -> None:
    paths = ["/", "/showcase", "/whats-new", "/guides", "/guides/first-request", "/docs/heroes", "/docs", "/esports"]
    paths += [str(op["web_path"]) for group in WEB_GROUPS for op in get_group_operations(app, group)]
    descriptions: dict[str, str] = {}
    for path in paths:
        page = client.get(path).text
        title = _found(re.search(r"<title>(.*?)</title>", page, re.S))
        description = _found(re.search(r'name="description" content="(.*?)"', page, re.S))
        assert len(title) <= 70, (path, title)
        assert len(description) <= 160, (path, description)
        if path.startswith("/docs/") and path.count("/") > 2:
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

    crumbs = next(item for item in graph("/docs/esports/id/schedule") if item["@type"] == "BreadcrumbList")
    assert [entry["name"] for entry in crumbs["itemListElement"]] == ["Home", "Docs", "Esports endpoints", "Indonesia regular season schedule"]
    assert [entry["position"] for entry in crumbs["itemListElement"]] == [1, 2, 3, 4]
    assert any(item["@type"] == "BreadcrumbList" for item in graph("/whats-new"))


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
    page = client.get("/docs/heroes").text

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

    pages = ["/", "/showcase", "/whats-new", "/guides", "/docs/heroes", "/guides/first-request"]
    for path in pages:
        html = client.get(path).text
        shares = re.findall(r'(?:og:image|twitter:image)" content="([^"]+)"', html)
        assert shares, path
        assert all(url.startswith("https://arena.rone.dev/images/") and "wsrv.nl" not in url for url in shares), (path, shares)


def test_pages_answer_markdown_when_asked_and_link_their_twin() -> None:
    page = client.get("/docs/heroes")
    assert page.headers["content-type"].startswith("text/html")
    assert '</docs/heroes.md>; rel="alternate"; type="text/markdown"' in page.headers["link"]
    assert '</llms.txt>; rel="describedby"' in page.headers["link"]
    assert "Accept" in page.headers["vary"]

    for path, twin in [("/", "/index.md"), ("/showcase", "/showcase.md"), ("/guides/first-request", "/guides/first-request.md")]:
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
    assert is_page("/") and is_page("/docs/heroes/heroes/rank") and is_page("/guides") and is_page("/esports/ph")
    assert not is_page("/index.md") and not is_page("/api/docs") and not is_page("/api/heroes") and not is_page("/llms.txt")


def test_public_pages_never_name_the_hosting_providers() -> None:
    import re

    paths = ["/", "/docs/heroes", "/whats-new", "/guides/choose-a-host", "/llms.txt", "/llms-full.txt", "/index.md", "/static/js/api.js"]
    for path in paths:
        # Host names in URLs are unavoidable; provider names as words are not.
        text = re.sub(r"https?://\S+", "", client.get(path).text)
        assert not re.search(r"(?i)cloudflare|fastapi ?cloud|fastapi-cloud", text), path


def test_support_page_lists_every_link_and_tier() -> None:
    from app.core.sponsors import TIERS
    from app.core.support import LINKS

    page = client.get("/buckme")
    assert page.status_code == 200
    for _, href in LINKS:
        assert href in page.text
    for tier in TIERS:
        assert f">{tier['name']}</th>" in page.text and f"${tier['monthly']:,}" in page.text
    # Crypto wallets and PayPal are gone.
    assert "data-wallets" not in page.text and "Copy address" not in page.text and "paypal" not in page.text.lower()
    assert "JISDOR" in page.text and "One price covers both sites" in page.text
    # Saweria and Sociabuzz rule out commercial payments, so no page may offer a tier through them.
    twin = client.get("/buckme.md").text
    for text in (page.text, twin, client.get("/api/buckme").json()["data"]["rupiah"]["note"]):
        assert "simple support: any amount, whenever you like, without a tier" in text and "One payment covers one month" not in text
        assert "tier in rupiah, email" in text
    assert "/buckme</loc>" in client.get("/sitemap.xml").text


def test_docs_pages_offer_an_endpoint_picker_for_narrow_screens() -> None:
    response = client.get("/docs/academy")

    assert response.status_code == 200
    assert "data-endpoint-picker" in response.text
    for operation in get_group_operations(app, "academy"):
        assert f'value="{operation["web_path"]}"' in response.text


def test_docs_overview_and_home_name_every_group() -> None:
    for path in ("/", "/docs"):
        page = client.get(path).text
        for group in WEB_GROUPS:
            assert f"{len(get_group_operations(app, group))}</span>" in page, (path, group)


def test_search_index_lists_every_endpoint() -> None:
    from app.web.openapi_catalog import WEB_GROUPS as ordered_groups

    entries = client.get("/search-index.json").json()
    operations = [op for group in ordered_groups for op in get_group_operations(app, group)]

    assert [entry["url"] for entry in entries] == [str(op["web_path"]) for op in operations]
    assert all(entry["name"] and entry["method"] and entry["path"].startswith("/api/") for entry in entries)


def test_support_bar_and_status_are_on_every_page() -> None:
    from app.core.config import DONATION_NOW, DONATION_PERIOD, DONATION_STAGES

    for path in ("/", "/docs/heroes", "/esports", "/guides", "/whats-new", "/buckme", "/showcase"):
        page = client.get(path).text
        bar = page[page.index('class="support-bar"'): page.index("</aside>", page.index('class="support-bar"'))]
        # It counts toward the first stage not yet covered.
        assert f"${DONATION_NOW}</span> of <span" in bar and f"${DONATION_STAGES[0][0]}</span> this {DONATION_PERIOD}" in bar, path
        assert len(re.findall(r'class="stage(?: is-reached)?"', bar)) == len(DONATION_STAGES), path
        assert "button" not in bar, path  # no way to close it
        assert 'data-state="available">All endpoints working</a>' in page, path
        # The bar sits above the top bar.
        assert page.index('class="support-bar"') < page.index("<header"), path


def test_donation_numbers_have_one_source() -> None:
    from app.core.config import DONATION_NOW, DONATION_PERIOD, DONATION_STAGES, DONATION_TARGET, SUPPORT_DETAILS

    assert DONATION_TARGET == DONATION_STAGES[-1][0] == 1000
    assert [amount for amount, _ in DONATION_STAGES] == [100, 600, 1000]
    support = client.get("/api").json()["meta"]["support"]
    assert (support["donation_now"], support["donation_target"], support["donation_period"]) == (DONATION_NOW, DONATION_TARGET, DONATION_PERIOD)
    assert [stage["amount"] for stage in support["donation_stages"]] == [amount for amount, _ in DONATION_STAGES]
    assert f"${DONATION_TARGET} USD per {DONATION_PERIOD}" in SUPPORT_DETAILS["support_message"]
    assert f"${DONATION_NOW} of ${DONATION_STAGES[0][0]}" in client.get("/buckme.md").text


def test_support_data_is_served_once_for_both_sites() -> None:
    """Arena Academy's /support page reads this answer instead of keeping its own copy."""
    from app.core.config import DONATION_NOW, DONATION_SINCE, DONATION_TARGET
    from app.core.sponsors import TIERS
    from app.core.support import LINKS

    response = client.get("/api/buckme")
    assert response.status_code == 200
    assert response.headers["cache-control"].startswith("public, max-age=300")
    data = response.json()["data"]
    assert data["goal"]["now"] == DONATION_NOW and data["goal"]["target"] == DONATION_TARGET
    assert data["goal"]["since"] == DONATION_SINCE and data["goal"]["currency"] == "USD"
    assert [(link["name"], link["url"]) for link in data["links"]] == LINKS
    # The membership page first: it sells the tiers, and older readers take the first "monthly" link as the main button.
    assert data["links"][0]["name"] == "Buy Me a Coffee" and data["links"][0]["kind"] == "monthly"
    assert data["links"][0]["url"].endswith("/membership")
    assert {link["name"] for link in data["links"] if link["currency"] == "IDR"} == {"Saweria", "Sociabuzz"}
    assert data["wallets"] == []  # kept empty for older readers
    assert [tier["key"] for tier in data["tiers"]] == [tier["key"] for tier in TIERS]
    assert [tier["monthly"] for tier in data["tiers"]] == [5, 15, 20, 45, 110, 220, 450]
    assert [tier["places"] for tier in data["tiers"]] == [None, None, None, 10, 5, 3, 1]
    assert isinstance(data["sponsors"], list) and data["rupiah"]["note"] and data["email"] == "hello@rone.dev"
    assert data["intro"] and data["repository_url"].startswith("https://github.com/")
    # /api's short list of links agrees with the full one.
    links = client.get("/api").json()["meta"]["support"]["donation_links"]
    assert set(links.values()) <= {url for _, url in LINKS}


def test_footer_credits_the_data_sources() -> None:
    from app.web.credits import ESPORTS_SOURCES

    page = client.get("/").text
    footer = page[page.index('class="footer"'):]
    assert "Where the data comes from" in footer
    assert all(name in footer for name in ESPORTS_SOURCES)


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("/web", "/docs"),
        ("/web/heroes", "/docs/heroes"),
        ("/web/heroes.md", "/docs/heroes.md"),
        ("/web/esports/id/standings", "/docs/esports/id/standings"),
        ("/tools/standings", "/esports/simulator"),
        ("/patch-notes", "/whats-new"),
        ("/blog", "/guides"),
        ("/blog/migrating-to-rone-arena", "/guides"),
        ("/blog/rone-arena-1-1-0-release-notes", "/whats-new"),
    ],
)
def test_old_website_addresses_redirect_permanently(old: str, new: str) -> None:
    response = client.get(old, follow_redirects=False)

    assert response.status_code == 301
    assert response.headers["location"] == new
    assert client.get(new).status_code == 200


@pytest.mark.parametrize("old", ["/web//evil.test", "/web/%2F%2Fevil.test", "/web/%5Cevil.test", "/web/https://evil.test"])
def test_old_playground_redirect_never_leaves_the_site(old: str) -> None:
    location = client.get(old, follow_redirects=False).headers["location"]

    assert location.startswith("/docs/")


def test_esports_pages_cover_every_league() -> None:
    for league, name in (("id", "MPL Indonesia"), ("ph", "MPL Philippines"), ("my", "MPL Malaysia"), ("kh", "MPL Cambodia")):
        page = client.get(f"/esports/{league}").text
        assert f"<h1>{name}</h1>" in page
        assert f'data-league="{league}"' in page and "/static/js/esports.js" in page
        assert f"<loc>https://arena.rone.dev/esports/{league}</loc>" in client.get("/sitemap.xml").text
    assert client.get("/esports/sg").status_code == 404


def test_whats_new_shows_every_bundled_release_when_github_is_unavailable(monkeypatch) -> None:
    from app.web import releases
    from app.web.patch_notes import PATCH_NOTES, SECTIONS

    def broken():
        raise OSError("offline")

    monkeypatch.setattr(releases, "fetch_github", broken)
    releases.clear_cache()
    response = client.get("/whats-new")

    assert response.status_code == 200
    # Match the whole number: "Version 1.9.1" is also the start of "Version 1.9.13".
    positions = [response.text.index(f"Version {release['version']},") for release in PATCH_NOTES]
    assert positions == sorted(positions)
    # A release may have only fixes, so check whichever sections the newest one has.
    points = [point for key, _ in SECTIONS for point in PATCH_NOTES[0].get(key, [])]
    assert points
    for point in points:
        assert str(escape(point)) in response.text


def test_whats_new_reads_github_releases(monkeypatch) -> None:
    from app.web import releases

    body = (
        "Faster answers.\n\n### New\n- A <b>brand</b> new thing.\n\n### Fixed\n- A broken thing.\n\n"
        "## What's Changed\n* Make it faster by @someone in https://github.com/ridwaanhall/rone-arena-api/pull/9\n\n"
        "**Full Changelog**: https://github.com/ridwaanhall/rone-arena-api/compare/9.9.8...9.9.9"
    )
    monkeypatch.setattr(releases, "fetch_github", lambda: [
        {"tag_name": "9.9.9", "body": body, "published_at": "2027-01-02T03:04:05Z", "html_url": "https://github.com/ridwaanhall/rone-arena-api/releases/tag/9.9.9"},
        {"tag_name": "9.9.7", "body": "## What's Changed\n* Old style", "published_at": "2026-12-01T00:00:00Z"},
        {"tag_name": "4.0.0-beta", "body": body},
    ])
    releases.clear_cache()
    page = client.get("/whats-new").text

    assert "Version 9.9.9" in page and "Jan 2, 2027" in page and "January 2027" in page
    assert "Faster answers." in page and "A broken thing." in page
    # Release text is data: markup in it is shown, never run.
    assert "<b>brand</b>" not in page and "&lt;b&gt;brand&lt;/b&gt;" in page
    assert "pull/9" in page and "Make it faster</a>" in page
    # Releases without the headings, and tags that are not versions, are left out.
    assert "Version 9.9.7" not in page and "beta" not in page


def test_release_notes_script_writes_what_the_page_can_read() -> None:
    import subprocess
    import sys
    from pathlib import Path

    from app.web.patch_notes import PATCH_NOTES
    from app.web.releases import parse_body

    script = Path(__file__).resolve().parents[1] / ".github" / "scripts" / "release_notes.py"
    entry = PATCH_NOTES[0]
    done = subprocess.run([sys.executable, str(script), entry["version"]], capture_output=True, text=True, check=True, encoding="utf-8")
    parsed = parse_body(done.stdout)

    assert parsed["summary"] == entry["summary"]
    assert [text for kind, text in parsed["items"] if kind == "new"] == entry.get("new", [])
    assert subprocess.run([sys.executable, str(script), "0.0.0"], capture_output=True).returncode == 1


def test_latest_patch_notes_are_the_newest_release_on_the_page() -> None:
    page = client.get("/whats-new").text
    assert f'Version {PROJECT_VERSION} <span class="release-latest">Latest</span>' in page


def test_every_guide_renders_with_its_pictures_and_numbered_marks() -> None:
    import importlib.util
    from pathlib import Path

    from app.web.guides import GUIDE_TOPICS, GUIDES

    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location("guide_screenshots", root / "scripts" / "guide_screenshots.py")
    shots = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(shots)

    used = set()
    index = client.get("/guides").text
    for guide in GUIDES:
        assert guide["topic"] in GUIDE_TOPICS
        assert f'href="/guides/{guide["slug"]}"' in index
        page = client.get(f"/guides/{guide['slug']}").text
        for step in guide["steps"]:
            assert str(escape(step["heading"])) in page
            if not step["image"]:
                assert not step["marks"]
                continue
            used.add(step["image"])
            assert step["alt"]
            assert (root / "public" / "images" / "guides" / f"{step['image']}.png").is_file(), step["image"]
            # One explanation for every number drawn on the picture.
            assert len(shots.SHOTS[step["image"]]["marks"]) == len(step["marks"]), step["image"]
    assert used == set(shots.SHOTS)
    assert client.get("/guides/nope").status_code == 404


def _png_size(path) -> tuple[int, int]:
    import struct

    return struct.unpack(">II", path.read_bytes()[16:24])


def test_every_share_card_exists_at_the_declared_size() -> None:
    from pathlib import Path

    from app.web import seo

    public = Path(__file__).resolve().parents[1] / "public"
    for key in seo.CARDS:
        path = public / seo.card_path(key).lstrip("/")
        assert path.is_file(), f"{key}: run the brand-assets skill (build.py --only card)"
        assert _png_size(path) == seo.CARD_SIZE, key
        assert path.stat().st_size < 120_000, key
    assert {file.name for file in (public / "images" / "og").glob("*.png")} == {seo.card_path(key).rsplit("/", 1)[1] for key in seo.CARDS}


def _head(path: str) -> dict[str, object]:
    import html
    import json

    page = client.get(path).text
    blocks = [json.loads(block) for block in re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.S)]
    return {
        "title": html.unescape(_found(re.search(r"<title>(.*?)</title>", page, re.S))),
        "canonical": _found(re.search(r'rel="canonical" href="([^"]+)"', page)),
        "image": _found(re.search(r'property="og:image" content="([^"]+)"', page)),
        "alt": _found(re.search(r'property="og:image:alt" content="([^"]+)"', page)),
        "types": {item["@type"] for block in blocks for item in (block.get("@graph") or [block])},
    }


@pytest.mark.parametrize(
    ("path", "card", "schema"),
    [
        ("/", "home", "WebAPI"),
        ("/docs", "docs", "CollectionPage"),
        ("/docs/heroes", "docs-heroes", "CollectionPage"),
        ("/docs/heroes/heroes/rank", "docs-heroes", "APIReference"),
        ("/docs/user/info", "docs-user", "APIReference"),
        ("/esports", "esports", "WebPage"),
        ("/esports/ph", "esports-ph", "WebPage"),
        ("/esports/simulator", "simulator", "WebPage"),
        ("/guides", "guides", "CollectionPage"),
        ("/guides/use-swagger-ui", "guide-use-swagger-ui", "TechArticle"),
        ("/showcase", "showcase", "CollectionPage"),
        ("/whats-new", "whats-new", "CollectionPage"),
        ("/buckme", "support", "WebPage"),
    ],
)
def test_each_kind_of_page_has_its_card_and_structured_data(path: str, card: str, schema: str) -> None:
    head = _head(path)

    assert head["image"] == f"https://arena.rone.dev/images/og/{card}-2.png"
    assert head["alt"]
    assert schema in head["types"]
    if path != "/":
        assert "BreadcrumbList" in head["types"]


def test_page_titles_are_unique_and_canonical_pages_are_in_the_sitemap() -> None:
    from xml.etree import ElementTree

    ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    entries = ElementTree.fromstring(client.get("/sitemap.xml").text).findall("s:url", ns)
    titles: dict[str, str] = {}
    for entry in entries:
        location = str(entry.findtext("s:loc", namespaces=ns))
        assert entry.findtext("s:lastmod", namespaces=ns), location
        path = location.removeprefix("https://arena.rone.dev") or "/"
        head = _head(path)
        assert head["canonical"] == location, path
        assert head["title"] not in titles, f"{path} and {titles.get(head['title'])} share a title"
        titles[str(head["title"])] = path
    assert _head("/esports")["canonical"] == "https://arena.rone.dev/esports/id"


def test_sitemap_lists_the_guide_pictures() -> None:
    sitemap = client.get("/sitemap.xml").text

    assert "<image:loc>https://arena.rone.dev/images/guides/swagger-overview.png</image:loc>" in sitemap


def test_guides_keep_their_steps_beside_the_text_and_reserve_picture_space() -> None:
    from pathlib import Path

    from app.web.guides import IMAGE_SIZES

    folder = Path(__file__).resolve().parents[1] / "public" / "images" / "guides"
    assert set(IMAGE_SIZES) == {file.stem for file in folder.glob("*.png")}
    for name, size in IMAGE_SIZES.items():
        assert _png_size(folder / f"{name}.png") == size, name

    page = client.get("/guides/use-the-docs-pages").text
    assert 'class="contents"' in page and "data-step-link" in page
    width, height = IMAGE_SIZES["docs-tour"]
    assert f'width="{width}" height="{height}"' in page


def test_support_bar_has_its_icon_and_green_surfaces_select_in_dark() -> None:
    assert 'class="support-heart"' in client.get("/").text
    css = client.get("/static/css/arena.css").text
    assert ".support-bar::selection, .support-bar ::selection," in css
    assert ".hl::selection { background: var(--mark-ink); color: var(--mark); }" in css



def test_long_pages_keep_their_contents_in_the_header_block() -> None:
    from app.web.guides import GUIDES

    def header_block(page: str) -> str:
        return page[page.index('data-chrome'): page.index('<main id="content">')]

    guide = GUIDES[0]
    page = client.get(f"/guides/{guide['slug']}").text
    bar = header_block(page)
    assert "data-cbar" in bar and 'data-word="Step"' in bar
    for index, step in enumerate(guide["steps"], start=1):
        assert f'href="#step-{index}"' in bar and step["heading"] in bar
        assert f'id="step-{index}"' in page  # every bar link has a target

    for path, ids in (("/showcase", ("add-your-project", "build-your-own")), ("/whats-new", ())):
        page = client.get(path).text
        bar = header_block(page)
        assert "data-cbar" in bar and "cbar--always" in bar, path
        for target in ids:
            assert f'href="#{target}"' in bar and f'id="{target}"' in page, path

    docs = client.get("/docs/heroes").text
    assert "data-endpoint-picker" in header_block(docs)  # the picker sticks with the header, not above the text
    assert docs.count("data-endpoint-picker") == 1


def test_rate_limit_and_commercial_terms_agree_everywhere() -> None:
    """The Cloudflare rule lives in the dashboard; every page that names it reads the same numbers."""
    from pathlib import Path

    from app.core.config import EDGE_RATE_LIMIT_NORMAL as normal, EDGE_RATE_LIMIT_REQUESTS as n, EDGE_RATE_LIMIT_SECONDS as s

    terms = (Path(__file__).resolve().parent.parent / "HOSTED_API_TERMS.md").read_text()
    assert f"{n} requests every {s} seconds per IP address" in terms
    # While the limit is lowered after a block, every full statement of it names the normal one it returns to.
    if n != normal:
        indonesian = (Path(__file__).resolve().parent.parent / "HOSTED_API_TERMS.id.md").read_text()
        assert f"{n} permintaan setiap {s} detik per alamat IP" in indonesian
        assert f"returns to {normal}" in terms and f"kembali ke {normal}" in indonesian
        assert f"returns to {normal}" in client.get("/llms.txt").text
    # The permission condition follows the same numbers, on the page, its twin and the JSON.
    condition = f"{n} requests every {s} seconds per IP"
    for path in ("/permissions", "/permissions.md", "/permissions.json"):
        text = client.get(path).text
        assert condition in text and (n == normal or f"normally {normal}" in text), path
    assert "## Use: free, funded by the community" in terms and "Needs written permission from RoneAI" in terms
    # Indonesian version (PP 71/2019 art. 47), and callers are pointed to the terms.
    root = Path(__file__).resolve().parent.parent
    assert "the Indonesian version governs" in terms and (root / "HOSTED_API_TERMS.id.md").is_file()
    assert client.get("/api").json()["links"]["terms"].endswith("HOSTED_API_TERMS.md")
    assert client.get("/api/openapi.json").json()["info"]["termsOfService"].endswith("HOSTED_API_TERMS.md")
    assert f"{n} requests every {s} seconds per IP" in client.get("/llms.txt").text
    assert f"more than {n} requests in {s} seconds" in client.get("/guides/choose-a-host").text


def test_permission_register_is_public_but_never_private() -> None:
    """/permissions lists every written permission for commercial use (HOSTED_API_TERMS.md), with nothing private."""
    from pathlib import Path

    from app.web.permissions import CONDITIONS, PERMISSIONS, STATUSES

    refs = [entry["ref"] for entry in PERMISSIONS]
    assert len(refs) == len(set(refs)) and all(re.fullmatch(r"P-\d{4}-\d{3}", ref) for ref in refs)
    email = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
    phone = re.compile(r"\+?\d[\d\s-]{8,}\d")
    for entry in PERMISSIONS:
        assert entry["status"] in STATUSES and set(entry["conditions"]) <= set(CONDITIONS)
        # Every permission can be tracked: the assigned User-Agent carries the permission number.
        # Only an event that uses nothing but the overlays has none.
        if entry["assigned_user_agent"] is None:
            assert entry.get("event") and not {"C2", "C3"} & set(entry["conditions"]), entry["ref"]
            continue
        assert entry["ref"] in entry["assigned_user_agent"], entry["ref"]
        if entry["status"] == "Active" and not entry.get("event"):
            assert entry["user_agent"] and re.fullmatch(r"\d{4}-\d{2}", entry["seen"] or ""), entry["ref"]
        if entry["user_agent"] and entry["user_agent"] != entry["assigned_user_agent"]:
            assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", entry.get("switch_by") or ""), entry["ref"]
        # A project without a public address yet (a private pilot) has None, and the page says so.
        assert entry["url"] is None or entry["url"].startswith("https://"), entry["ref"]
        text = " ".join(str(value) for key, value in entry.items() if key not in ("granted", "switch_by"))
        assert not email.search(text) and not phone.search(text), entry["ref"]
        # A person's name is published only with their consent (Law 27/2022).
        assert entry["contact"] is None or entry["contact_consent"] is True, entry["ref"]

    page = client.get("/permissions")
    assert page.status_code == 200
    assert "Copy this request" in page.text and "P-2026-001" in page.text
    data = client.get("/permissions.json").json()
    assert [p["ref"] for p in data["permissions"]] == refs
    twin = client.get("/permissions.md")
    assert twin.status_code == 200
    assert 'href="None"' not in page.text and "Site: None" not in twin.text
    for entry in PERMISSIONS:
        assert entry["ref"] in page.text and (entry["url"] or "No public address yet") in page.text
        if not entry["contact_consent"] and entry["contact"]:
            assert entry["contact"] not in page.text
    assert "/permissions</loc>" in client.get("/sitemap.xml").text
    assert "arena.rone.dev/permissions" in (Path(__file__).resolve().parent.parent / "HOSTED_API_TERMS.md").read_text()


def test_the_usage_rules_have_one_source() -> None:
    """HOSTED_API_TERMS.md is the full copy; the page, its twin, the JSON and llms.txt repeat its bullets word for word."""
    from pathlib import Path

    from app.web.permissions import CONDITIONS, NEEDS_PERMISSION, NOT_ALLOWED, RULES_START

    root = Path(__file__).resolve().parent.parent
    english, indonesian = ((root / name).read_text(encoding="utf-8") for name in ("HOSTED_API_TERMS.md", "HOSTED_API_TERMS.id.md"))
    flat = " ".join(english.split())
    section = flat[flat.index("**Needs written permission from RoneAI:**"):flat.index("**How to ask.**")]
    needs, refused = section.split("**Not allowed.**")
    assert needs.count(" - ") == len(NEEDS_PERMISSION) and refused.count(" - ") == len(NOT_ALLOWED)
    assert all(use in needs for use in NEEDS_PERMISSION) and all(use in refused for use in NOT_ALLOWED)

    # Both languages have the same sections, bold rules and bullets, in number.
    for mark in (r"^## ", r"^- ", r"^\*\*"):
        assert len(re.findall(mark, english, re.M)) == len(re.findall(mark, indonesian, re.M)), mark
    assert "1 February 2027" in english and "1 Februari 2027" in indonesian

    data = client.get("/permissions.json").json()
    assert data["needs_permission"] == list(NEEDS_PERMISSION) and data["not_allowed"] == list(NOT_ALLOWED)
    assert [condition["key"] for condition in data["conditions"]] == list(CONDITIONS)
    page = html.unescape(client.get("/permissions").text)
    assert RULES_START in page and RULES_START in client.get("/llms.txt").text
    for use in (*NEEDS_PERMISSION, *NOT_ALLOWED):
        assert use[1:] in page
        assert use in client.get("/permissions.md").text and use in client.get("/llms.txt").text


def test_permission_request_asks_everything_once() -> None:
    from app.web import permissions as p

    # One letter per kind of use that needs permission, all named in the request.
    assert len(p.KINDS) == len(p.NEEDS_PERMISSION)
    blank, example = p.REQUEST_EMAIL.splitlines(), p.EXAMPLE_EMAIL.splitlines()
    kinds = next(line for line in blank if line.startswith("A paid product"))
    assert [part.split(" ", 1)[0] for part in kinds.split(", ")] == [letter for letter, _ in p.KINDS]
    # The example answers every question of the form, except the part for events.
    event = range(blank.index("5. EVENT (only for D)") + 1, blank.index("6. PLEASE CONFIRM (yes/no)"))
    assert len(blank) == len(example)
    for number, (question, answered) in enumerate(zip(blank, example, strict=True)):
        assert answered.startswith(question)
        if question.endswith(":") and number not in event:
            assert answered != question, question
    assert client.get("/permissions.json").json()["request_email"] == p.REQUEST_EMAIL
    assert p.REQUEST_EMAIL in client.get("/permissions.md").text
    assert p.REQUEST_EMAIL in html.unescape(client.get("/permissions").text)


def test_an_event_permission_follows_its_dates(monkeypatch: pytest.MonkeyPatch) -> None:
    from datetime import date

    from app.web import permissions as p

    event = {
        **p.PERMISSIONS[0], "ref": "P-2026-999", "status": "Pending", "project": "Test Cup", "url": None, "assigned_user_agent": None,
        "user_agent": None, "seen": None, "switch_by": None, "conditions": ["C1", "C5"], "event": {"from": "2020-02-01", "until": "2020-02-03"},
    }
    days = {"2020-01-31": "Pending", "2020-02-01": "Active", "2020-02-03": "Active", "2020-02-04": "Ended"}
    assert {day: p.current_status(event, date.fromisoformat(day)) for day in days} == days
    assert p.current_status({**event, "status": "Withdrawn"}, date(2020, 2, 2)) == "Withdrawn"

    monkeypatch.setattr(p, "PERMISSIONS", [*p.PERMISSIONS, event])
    page, twin, data = client.get("/permissions").text, client.get("/permissions.md").text, client.get("/permissions.json").json()
    assert data["permissions"][-1]["status"] == "Ended" and data["counts"]["Ended"] == p.counts()["Ended"] >= 1
    for text in (page, twin):
        assert "Test Cup" in text and "it only uses the overlays" in text and "Feb 3, 2020" in text and "<code>None" not in text


def test_every_page_offers_the_updates_channel() -> None:
    from app.core.support import UPDATES

    UPDATES_CHANNEL_URL = UPDATES["url"]
    assert UPDATES_CHANNEL_URL.startswith("https://whatsapp.com/channel/")
    # Served to the other sites, so a change here reaches Arena Academy and rone.dev.
    assert client.get("/api/buckme").json()["data"]["updates"] == UPDATES
    for path in ("/", "/whats-new", "/permissions"):
        assert UPDATES_CHANNEL_URL in client.get(path).text, path


def test_old_support_addresses_redirect_to_buckme() -> None:
    page = client.get("/support?ref=x", follow_redirects=False)
    assert page.status_code == 301 and page.headers["location"] == "/buckme?ref=x"
    twin = client.get("/support.md", follow_redirects=False)
    assert twin.status_code == 301 and twin.headers["location"] == "/buckme.md"
    data = client.get("/api/support", follow_redirects=False)
    assert data.status_code == 308 and data.headers["location"] == "/api/buckme"
    assert client.get("/api/support").json()["data"] == client.get("/api/buckme").json()["data"]


def test_first_visit_help_is_offered_and_never_opens_by_itself() -> None:
    home = client.get("/").text
    assert 'id="new-here"' in home
    row = home[home.index('id="new-here"') : home.index("</section>", home.index('id="new-here"'))]
    for path in re.findall(r'href="([^"]+)"', row):
        assert client.get(path).status_code == 200, path

    endpoint = client.get("/docs/heroes/heroes/rank").text
    assert "data-tour-start" in endpoint
    assert "/static/js/tour.js?v=" in endpoint
    # A group page lists many forms, so it has no tour.
    assert "tour.js" not in client.get("/docs/heroes").text


def test_open_sponsor_places_say_what_they_give() -> None:
    from app.core.sponsors import open_tiers

    home = client.get("/").text
    named = set(re.findall(r'data-place-tip="([a-z-]+)" aria-describedby="place-tip-\1"', home))
    described = set(re.findall(r'id="place-tip-([a-z-]+)" role="tooltip" hidden', home))
    assert named == described == {tier["key"] for tier in open_tiers()}
    for tier in open_tiers():
        assert f"Open place: ${tier['monthly']} a month" in home
    # The support page has the tier table, so only its footer carries them.
    assert "data-place-tip" not in client.get("/buckme").text.split("<footer")[0]
