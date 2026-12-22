from __future__ import annotations

import random
import sys
from functools import cache
from typing import TYPE_CHECKING, Any

from app.core.exceptions import AppError
from app.core.images import wsrv_json

if TYPE_CHECKING:
    import httpx

# httpx is imported on first use, never at startup: the Cloudflare Worker snapshots the memory of everything imported
# at startup, the snapshot has a hard cap (error 10021, "Python startup exceeded memory limits"), and httpx is about
# 1.7 MB of it. Upstream calls go through `_get_client`, which imports it; `request_text` does without it on the Worker.

# Running as a Cloudflare Python Worker (Pyodide).
ON_WORKER = sys.platform == "emscripten"
_TIMEOUT_SECONDS = 30.0


class UpstreamHeaderBuilder:
    USER_AGENTS = [
        # --- Android (Samsung, Pixel, Xiaomi, OnePlus) ---
        "Mozilla/5.0 (Linux; Android 14; SM-S928B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Mobile Safari/537.36",
        "Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Mobile Safari/537.36",
        "Mozilla/5.0 (Linux; Android 12; SM-G991B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Mobile Safari/537.36",
        "Mozilla/5.0 (Linux; Android 11; Redmi Note 10) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/139.0.0.0 Mobile Safari/537.36",
        "Mozilla/5.0 (Linux; Android 14; OnePlus 11) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Mobile Safari/537.36",

        # --- iOS (iPhone, iPad) ---
        "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1",
        "Mozilla/5.0 (iPhone; CPU iPhone OS 16_7_8 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.7 Mobile/15E148 Safari/604.1",
        "Mozilla/5.0 (iPhone; CPU iPhone OS 15_6 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/15.6 Mobile/15E148 Safari/604.1",
        "Mozilla/5.0 (iPad; CPU OS 17_4 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4 Mobile/15E148 Safari/604.1",
        "Mozilla/5.0 (iPad; CPU OS 16_6 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.6 Mobile/15E148 Safari/604.1",

        # --- Windows (Chrome, Firefox, Edge) ---
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36",
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:128.0) Gecko/20100101 Firefox/128.0",
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Edge/143.0.0.0 Safari/537.36",
        "Mozilla/5.0 (Windows NT 11.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36",

        # --- macOS (Safari, Chrome, Firefox) ---
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_5) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36",
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_5) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Safari/605.1.15",
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 13_6) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36",
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 13_6; rv:128.0) Gecko/20100101 Firefox/128.0",

        # --- Linux (Ubuntu, Fedora) ---
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36",
        "Mozilla/5.0 (X11; Ubuntu; Linux x86_64; rv:128.0) Gecko/20100101 Firefox/128.0",
        "Mozilla/5.0 (X11; Fedora; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36",

        # --- Misc (Tablet, Legacy, Bots) ---
        "Mozilla/5.0 (Linux; Android 10; Galaxy Tab S6) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/138.0.0.0 Safari/537.36",
    ]

    @classmethod
    def get_random_user_agent(cls) -> str:
        return random.choice(cls.USER_AGENTS)

    @staticmethod
    def get_academy_header(lang: str, client_ip: str | None = None) -> dict[str, str]:
        headers = {
            "Content-Type": "application/json",
            "Origin": "https://www.mobilelegends.com",
            "Referer": "https://www.mobilelegends.com/",
            "User-Agent": UpstreamHeaderBuilder.get_random_user_agent(),
            "DNT": "1",
        }
        if client_ip:
            headers["X-Forwarded-For"] = client_ip
        if lang and lang != "en":
            headers["x-lang"] = lang
        return headers
    
    @staticmethod
    def normalize_auth_token(token: str) -> str:
        value = token.strip()
        if value.lower().startswith("bearer "):
            return value[7:].strip()
        return value

    @staticmethod
    def get_user_header(
        jwt: str | None = None,
        x_token: str | None = None,
        x_actid: str | None = None,
        x_appid: str | None = None,
        lang: str | None = None,
    ) -> dict[str, str]:
        headers = {
            "User-Agent": UpstreamHeaderBuilder.get_random_user_agent(),
            "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
            "Accept": "*/*",
            "Origin": "https://www.mobilelegends.com",
            "Referer": "https://www.mobilelegends.com/",
            "DNT": "1",
        }

        if jwt:
            normalized_jwt = UpstreamHeaderBuilder.normalize_auth_token(jwt)
            headers["authorization"] = normalized_jwt
            headers["x-token"] = normalized_jwt

        if x_actid:
            headers["x-actid"] = x_actid

        if x_appid:
            headers["x-appid"] = x_appid

        if x_token:
            headers["x-token"] = UpstreamHeaderBuilder.normalize_auth_token(x_token)

        if lang:
            headers["x-lang"] = lang

        return headers
    
    @staticmethod
    def get_esports_header(base_url: str) -> dict[str, str]:
        return {
            "User-Agent": UpstreamHeaderBuilder.get_random_user_agent(),
            "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
            "Origin": base_url,
            "Referer": f"{base_url}/",
            "DNT": "1",
        }

    @staticmethod
    def get_ip_check_header(client_ip: str | None = None) -> dict[str, str]:
        headers = {
            "User-Agent": UpstreamHeaderBuilder.get_random_user_agent(),
            "Accept": "*/*",
            "Origin": "https://www.mobilelegends.com",
            "Referer": "https://www.mobilelegends.com/",
            "DNT": "1",
        }
        if client_ip:
            headers["X-Forwarded-For"] = client_ip
        return headers


# One pooled client that lives as long as the process. httpx.Client is
# thread-safe (sync routes run in a threadpool), and reusing it keeps upstream
# TLS connections alive instead of paying a fresh handshake on every call.
# Created on first use, not at import: Cloudflare Workers snapshot the imported
# module state at deploy time, where building an SSL context is not allowed.
@cache
def _get_client() -> httpx.Client:
    import httpx

    return httpx.Client(timeout=_TIMEOUT_SECONDS, follow_redirects=True)


def _is_waf_block(status: int, content_type: str | None) -> bool:
    # The upstream's WAF (Tengine) answers bursts from one address with an HTML
    # "405" page instead of a rate-limit status. The API itself only speaks JSON.
    return status == 405 and "text/html" in (content_type or "")


def _waf_blocked(response: httpx.Response) -> bool:
    return _is_waf_block(response.status_code, response.headers.get("content-type"))


def _unreachable(exc: Exception) -> AppError:
    return AppError(status_code=502, code="UPSTREAM_REQUEST_FAILED", message="Failed to fetch data", details=str(exc))


def _check_status(status: int, *, waf_block: bool) -> None:
    if waf_block:
        raise AppError(
            status_code=429,
            code="UPSTREAM_RATE_LIMITED",
            message="The upstream service is rate-limiting requests right now. Try again in a minute.",
            details="Upstream firewall blocked the request",
        )
    if status != 200:
        raise AppError(
            status_code=status,
            code="UPSTREAM_REQUEST_FAILED",
            message="Failed to fetch data",
            details="Received non-200 response from upstream",
        )


def _fetch(method: str, url: str, headers: dict[str, str], **kwargs: Any) -> httpx.Response:
    client = _get_client()
    from httpx import HTTPError

    try:
        response = client.request(method, url, headers=headers, **kwargs)
        if _waf_blocked(response):
            # One retry: on Workers the next request often leaves from another address.
            response = client.request(method, url, headers=headers, **kwargs)
    except HTTPError as exc:
        raise _unreachable(exc) from exc

    _check_status(response.status_code, waf_block=_waf_blocked(response))
    return response


def _fetch_whole(url: str, headers: dict[str, str]) -> bytes:
    """GET ``url`` with the Worker's own ``fetch`` and take the body in one read (see ``request_text``)."""
    import js
    from pyodide.ffi import JsException, run_sync, to_js

    # httpx's Workers transport leaves the User-Agent out as well.
    sent = {name: value for name, value in headers.items() if name.lower() != "user-agent"}

    def attempt() -> tuple[int, bool, bytes]:
        options = {"headers": sent, "signal": js.AbortSignal.timeout(int(_TIMEOUT_SECONDS * 1000))}
        response = run_sync(js.fetch(url, to_js(options, dict_converter=js.Object.fromEntries)))
        body = run_sync(response.arrayBuffer()).to_bytes()
        return response.status, _is_waf_block(response.status, response.headers.get("content-type")), body

    try:
        status, waf_block, body = attempt()
        if waf_block:
            status, waf_block, body = attempt()
    except JsException as exc:
        raise _unreachable(exc) from exc
    _check_status(status, waf_block=waf_block)
    return body


def _send(method: str, url: str, headers: dict[str, str], **kwargs: Any) -> Any:
    response = _fetch(method, url, headers, **kwargs)
    try:
        return wsrv_json(response.json())
    except ValueError as exc:
        raise AppError(status_code=502, code="UPSTREAM_INVALID_RESPONSE", message="Failed to fetch data", details="Invalid JSON from upstream") from exc


def request_json(
    *,
    method: str,
    url: str,
    headers: dict[str, str],
    payload: dict[str, Any] | None = None,
    params: dict[str, Any] | None = None,
) -> Any:
    """Send a request whose body (if any) is JSON."""
    return _send(method, url, headers, json=payload, params=params)


def request_form(
    *,
    url: str,
    method: str,
    headers: dict[str, str],
    payload: dict[str, Any],
) -> Any:
    """Send a request whose body is form-encoded (the auth service)."""
    if method == "GET":
        return _send(method, url, headers)
    return _send(method, url, headers, data=payload)


def request_page(
    *,
    method: str,
    url: str,
    headers: dict[str, str],
    payload: dict[str, Any] | None = None,
) -> httpx.Response:
    """Fetch a page or fragment; the response is returned whole so callers can read cookies and text."""
    return _fetch(method, url, headers, data=payload)


def request_text(*, url: str, headers: dict[str, str]) -> str:
    """Fetch a page as text, cheaply enough for the Worker's CPU budget.

    A Worker copy has about 2 s of CPU for all it does, its own start included (error 1102 above it). There, httpx
    costs twice: importing it on a fresh copy, then one suspend and resume of Python, with a timer, for every 4 KB of
    body (600 of them for the Indonesian schedule, more than parsing it). So the Worker reads the whole body in one
    step instead. Use ``request_page`` where cookies or headers are needed.
    """
    if ON_WORKER:
        return _fetch_whole(url, headers).decode("utf-8", errors="replace")
    return _fetch("GET", url, headers).content.decode("utf-8", errors="replace")
