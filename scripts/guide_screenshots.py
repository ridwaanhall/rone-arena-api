"""Take the marked pictures used by the guides (`public/images/guides/`).

    uv run --with playwright python scripts/guide_screenshots.py [name ...]

Starts the app on a spare port and opens it in a browser under the public address, so the
pictures read like the live site. It needs the local `.env` (the pictures show real answers)
and uses the installed Microsoft Edge, or Chrome with `--channel chrome`.

Each shot lists the element behind every numbered mark, in the order of that step's `marks`
in `src/app/web/guides.py`.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "public" / "images" / "guides"
PORT = 8765
LOCAL = f"http://127.0.0.1:{PORT}"
SITE = "https://arena.rone.dev"
HOSTS = (SITE, "https://arena.fastapicloud.dev")
COUNTERS = "/docs/heroes/heroes/{hero_identifier}/counters"
SWAGGER_OP = '.opblock:has([data-path="/api/heroes/{hero_identifier}/counters"])'

# name: the selectors (one per mark), what to cut out of the page ("view", "marks" or a selector),
# `side` to put the numbers left of their frames, and `cap` to limit the height of a frame (by mark index).
SHOTS: dict[str, dict[str, Any]] = {
    "docs-tour": {"marks": [".subnav-tabs", "#endpoint-filter", ".index-list", ".bench-base", ".endpoint-route >> nth=0", ".search-trigger"], "clip": "view"},
    "docs-form": {"marks": ['[data-param-name="hero_identifier"]', '[data-param-name="days"]', '[data-param-name="rank"]', "[data-execute]", ".response-empty"], "clip": "marks"},
    "docs-answer": {"marks": ["[data-response-status]", ".response-bar .tabs", "[data-readable-mode-toggle]", "[data-response-readable]"], "clip": "view"},
    "docs-code": {"marks": ['[data-response-tab="code"]', "[data-languages-wrapper]", '[data-response-pane="code"] [data-copy-btn]', "[data-language-content]"], "clip": "view"},
    "docs-search": {"marks": [".palette-field", "#search-result-0", "#search-result-0 .palette-group"], "clip": "#search-dialog"},
    "swagger-overview": {"marks": [".information-container .title", ".btn.authorize", ".opblock-tag >> nth=0", ".opblock >> nth=0"], "clip": "view"},
    "swagger-try": {"marks": [f'{SWAGGER_OP} tr[data-param-name="hero_identifier"] input', f'{SWAGGER_OP} tr[data-param-name="rank"] select', f"{SWAGGER_OP} .btn.execute"], "clip": "marks", "side": True},
    "swagger-response": {"marks": [f"{SWAGGER_OP} .curl-command", f"{SWAGGER_OP} .request-url", f"{SWAGGER_OP} .live-responses-table tbody .response-col_status", f"{SWAGGER_OP} .live-responses-table tbody .highlight-code >> nth=0"], "clip": "marks", "side": True, "cap": {2: 36}},
    "swagger-authorize": {"marks": [".modal-ux input >> nth=0", ".modal-ux .auth-btn-wrapper .authorize"], "clip": ".modal-ux"},
    "home-base-url": {"marks": [".base-url .toggles", ".base-url code", "[data-base-url-copy]", "[data-live-rank]"], "clip": "view"},
    "esports-page": {"marks": [".subnav-tabs", ".standings-table", ".standings-table tr.cut", "[data-league-fixtures]", ".league-grid .request-line >> nth=0"], "clip": "view"},
    "simulator": {"marks": ["#mode-tabs", "#setup .field-row", "#table .table-scroll", "#match-list .match-row >> nth=0"], "clip": "marks"},
    "sign-in": {"marks": ["#signin-role-id", "#signin-zone-id", "#signin-send-vc", "#signin-vc"], "clip": "#signin-modal .dialog"},
}

_DRAW = """
({ boxes, inDialog, side }) => {
    const host = inDialog ? document.querySelector("dialog[open]") : document.body;
    const origin = inDialog ? host.getBoundingClientRect() : { x: -window.scrollX, y: -window.scrollY };
    if (inDialog) host.style.overflow = "visible";
    boxes.forEach((box, index) => {
        const left = box.x - origin.x, top = box.y - origin.y;
        const frame = document.createElement("div");
        frame.className = "guide-mark";
        frame.style.cssText = `position:absolute;left:${left - 4}px;top:${top - 4}px;width:${box.width + 8}px;height:${box.height + 8}px;` +
            "border:3px solid #e0245e;border-radius:6px;pointer-events:none;z-index:2147483646;box-sizing:border-box;";
        const number = document.createElement("div");
        number.className = "guide-mark";
        number.textContent = String(index + 1);
        const numberLeft = side ? left - 38 : left - 22;
        const numberTop = side ? top - 2 : top - 18;
        number.style.cssText = `position:absolute;left:${Math.max(numberLeft, inDialog ? -12 : 2)}px;top:${Math.max(numberTop, inDialog ? -12 : 2)}px;` +
            "width:30px;height:30px;border-radius:50%;background:#d4f53c;color:#121212;border:2px solid #121212;" +
            "font:700 15px/26px ui-monospace,Consolas,monospace;text-align:center;z-index:2147483647;pointer-events:none;";
        host.append(frame, number);
    });
}
"""


def _forward(route) -> None:
    """Serve the public addresses from the local app, so the pictures show them."""
    url = route.request.url
    for host in HOSTS:
        if url.startswith(host):
            response = route.fetch(url=LOCAL + url[len(host):], timeout=60000)
            route.fulfill(response=response)
            return
    route.continue_()


def _save(page, name: str) -> None:
    shot = SHOTS[name]
    boxes = []
    for selector in shot["marks"]:
        box = page.locator(selector).first.bounding_box()
        if box is None:
            raise SystemExit(f"{name}: nothing visible for {selector}")
        boxes.append(box)
    view = page.viewport_size
    clip_to = shot["clip"]
    in_dialog = clip_to == "#search-dialog"
    if clip_to == "view":
        # Nothing taller than the screen: a long list or table is framed down to the fold.
        for box in boxes:
            box["height"] = min(box["height"], max(view["height"] - box["y"] - 8, 24))
    for index, height in shot.get("cap", {}).items():
        boxes[index]["height"] = min(boxes[index]["height"], height)
    area = None
    if clip_to not in ("view", "marks"):
        area = page.locator(clip_to).first.bounding_box()
    page.evaluate(_DRAW, {"boxes": boxes, "inDialog": in_dialog, "side": shot.get("side", False)})
    scroll = page.evaluate("({x: window.scrollX, y: window.scrollY})")
    if clip_to == "view":
        page.screenshot(path=str(OUT / f"{name}.png"))
    else:
        if area:
            left, top, right, bottom = area["x"] - 40, area["y"] - 40, area["x"] + area["width"] + 40, area["y"] + area["height"] + 40
        else:
            left = min(box["x"] for box in boxes) - 60
            top = min(box["y"] for box in boxes) - 90
            right = max(box["x"] + box["width"] for box in boxes) + 40
            bottom = max(box["y"] + box["height"] for box in boxes) + 40
        left, right = max(left, 0), min(right, view["width"])
        top = max(top + scroll["y"], 0)
        bottom = bottom + scroll["y"]
        page.screenshot(path=str(OUT / f"{name}.png"), full_page=True, clip={"x": left, "y": top, "width": right - left, "height": bottom - top})
    page.evaluate("document.querySelectorAll('.guide-mark').forEach((node) => node.remove())")
    print("saved", name)


def _capture(page, wanted: set[str]) -> None:
    def goto(path: str, ready: str) -> None:
        page.goto(SITE + path, wait_until="load", timeout=90000)
        page.locator(ready).first.wait_for(timeout=90000)
        page.wait_for_timeout(1500)

    def take(name: str) -> None:
        if name in wanted:
            _save(page, name)

    if wanted & {"docs-tour", "docs-search"}:
        goto("/docs/heroes", ".endpoint-route")
        take("docs-tour")
        if "docs-search" in wanted:
            page.keyboard.press("/")
            page.fill("#search-input", "counters")
            page.locator("#search-result-0").wait_for()
            page.wait_for_timeout(500)
            take("docs-search")

    if wanted & {"docs-form", "docs-answer", "docs-code"}:
        goto(COUNTERS, "[data-execute]")
        page.fill('[data-param-name="hero_identifier"]', "miya")
        page.select_option('[data-param-name="rank"]', "mythic")
        page.select_option('[data-param-name="days"]', "7")
        def frame_form() -> None:
            page.locator(".params").first.evaluate("node => window.scrollTo(0, node.getBoundingClientRect().top + window.scrollY - 150)")
            page.wait_for_timeout(700)

        frame_form()
        take("docs-form")
        page.click("[data-execute]")
        page.locator("[data-response-wrapper]:not(.hidden) [data-response-status]:has-text('200')").wait_for(timeout=60000)
        page.wait_for_timeout(2000)
        frame_form()
        take("docs-answer")
        page.click('[data-response-tab="code"]')
        page.wait_for_timeout(500)
        take("docs-code")

    if wanted & {"swagger-overview", "swagger-try", "swagger-response"}:
        goto("/api/docs", ".opblock-tag")
        take("swagger-overview")
        if wanted & {"swagger-try", "swagger-response"}:
            op = page.locator(SWAGGER_OP).first
            op.locator(".opblock-summary-control").click()
            op.locator(".try-out__btn").click()
            op.locator('tr[data-param-name="hero_identifier"] input').fill("miya")
            op.locator('tr[data-param-name="rank"] select').select_option("mythic")
            op.locator('tr[data-param-name="days"] select').select_option("7")
            op.locator('tr[data-param-name="hero_identifier"]').scroll_into_view_if_needed()
            page.wait_for_timeout(800)
            take("swagger-try")
            op.locator(".btn.execute").click()
            op.locator(".live-responses-table").wait_for(timeout=60000)
            page.wait_for_timeout(2000)
            take("swagger-response")

    if "swagger-authorize" in wanted:
        goto("/api/docs", ".btn.authorize")
        page.click(".btn.authorize")
        page.locator(".modal-ux").wait_for()
        page.wait_for_timeout(500)
        take("swagger-authorize")

    if "home-base-url" in wanted:
        goto("/", "[data-live-rank-body] img")
        take("home-base-url")

    if "esports-page" in wanted:
        goto("/esports/id", "[data-league-fixtures] .score")
        take("esports-page")

    if "simulator" in wanted:
        goto("/esports/simulator", "#match-list .match-row")
        take("simulator")

    if "sign-in" in wanted:
        goto("/docs/user", "#user-signin-button")
        page.click("#user-signin-button")
        page.locator("#signin-role-id").wait_for()
        page.wait_for_timeout(500)
        take("sign-in")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("names", nargs="*", default=list(SHOTS))
    parser.add_argument("--channel", default="msedge", help="installed browser to drive")
    args = parser.parse_args()
    unknown = set(args.names) - set(SHOTS)
    if unknown:
        parser.error(f"unknown shots: {', '.join(sorted(unknown))}")

    from playwright.sync_api import sync_playwright

    OUT.mkdir(parents=True, exist_ok=True)
    # No analytics on the pictured pages, and plain upstream images so nothing waits on the proxy.
    env = {**os.environ, "DEBUG": "false", "ANALYTICS_HOST": "disabled.invalid"}
    server = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--app-dir", "src", "--port", str(PORT)],
        cwd=ROOT,
        env={**env, "PYTHONPATH": str(ROOT / "src")},
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        for _ in range(60):
            try:
                urllib.request.urlopen(f"{LOCAL}/favicon.ico", timeout=2)
                break
            except OSError:
                time.sleep(1)
        else:
            raise SystemExit("The app did not start. Run it by hand to see the error.")
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel=args.channel)
            context = browser.new_context(viewport={"width": 1440, "height": 900}, color_scheme="light")
            context.route("**/*googletagmanager.com/**", lambda route: route.abort())
            for host in HOSTS:
                context.route(f"{host}/**", _forward)
            _capture(context.new_page(), set(args.names))
            browser.close()
    finally:
        server.terminate()
        server.wait(timeout=20)
    return 0


if __name__ == "__main__":
    sys.exit(main())
