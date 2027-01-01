from __future__ import annotations

import hashlib
import json as jsonlib
import random
import re
import sys
from collections.abc import Callable
from datetime import UTC, datetime
from functools import cache
from time import monotonic
from typing import TYPE_CHECKING, Any
from urllib.parse import quote, urlencode, urlsplit

from app.core.exceptions import AppError
from app.core.images import wsrv_json
from app.utils.client_ip import get_player_headers

if TYPE_CHECKING:
    import httpx

# httpx is imported on first use, never at startup, and never on the Cloudflare Worker, which sends requests with its own
# `fetch` (`_worker_fetch`). A Worker copy has about 2 s of CPU for all it does, its own start included (error 1102 above
# it). The Worker has no compiled Python files, so importing httpx there compiles 60 of them: about 0.3 s, paid by the
# first request of every copy. At startup it does not fit either: the snapshot of everything imported then has a hard cap
# (error 10021, "Python startup exceeded memory limits"), and httpx is about 1.7 MB of it.

# Running as a Cloudflare Python Worker (Pyodide).
ON_WORKER = sys.platform == "emscripten"
_TIMEOUT_SECONDS = 30.0
# How long a host that showed its firewall block page is left alone.
BLOCK_PAUSE_SECONDS = 60
# Host -> when it may be called again. Per process: each Worker copy has its own.
_paused_until: dict[str, float] = {}
# A block page is logged this rarely per host and process: the Worker's daily log allowance is small.
BLOCK_LOG_SECONDS = 3600
_log_block_after: dict[str, float] = {}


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


def _unreachable(exc: Exception) -> AppError:
    return AppError(status_code=502, code="UPSTREAM_REQUEST_FAILED", message="Failed to fetch data", details=str(exc))


def _rate_limited(details: str) -> AppError:
    return AppError(
        status_code=429,
        code="UPSTREAM_RATE_LIMITED",
        message="The upstream service is rate-limiting requests right now. Try again in a minute.",
        details=details,
    )


def clear_blocks() -> None:
    _paused_until.clear()
    _log_block_after.clear()


# Sent headers that belong to a player or a visitor; a block page may repeat them.
_PRIVATE_HEADERS = ("authorization", "x-token", "x-forwarded-for", "user-agent", "accept-language")


def _block_report(url: str, sent: dict[str, str], response: httpx.Response | WorkerResponse) -> str:
    """What a firewall block page says, as one line of JSON, with everything private cut out.

    The upstream address is a secret, so the host is named by the first 12 characters of its SHA-256.
    """
    parts = urlsplit(url)
    private = [part for part in (url, parts.netloc, parts.path, parts.query) if len(part) > 3]
    private.extend(value for name, value in sent.items() if value and name.lower() in _PRIVATE_HEADERS)
    private = sorted({form for value in private for form in (value, quote(value, safe=""))}, key=len, reverse=True)

    def clean(text: str) -> str:
        for value in private:
            text = text.replace(value, "[cut]")
        return text

    page = re.sub(r"<style\b.*?</style>|data:[\w/+.-]+;base64,[\w+/=]+", "", response.text, flags=re.DOTALL | re.IGNORECASE)
    page = re.sub(r"\s+", " ", clean(page)).strip()
    if len(page) > 3000:  # The block's id tends to sit at the end.
        page = f"{page[:2000]} [...] {page[-1000:]}"
    return jsonlib.dumps(
        {
            "time": datetime.now(UTC).isoformat(timespec="seconds"),
            "host": hashlib.sha256(parts.netloc.encode()).hexdigest()[:12],
            "status": response.status_code,
            "headers": {name: clean(value)[:300] for name, value in response.headers.items() if name.lower() != "set-cookie"},
            "page": page,
        },
        ensure_ascii=False,
    )


def _log_block(url: str, sent: dict[str, str], response: httpx.Response | WorkerResponse) -> None:
    host = urlsplit(url).netloc
    if monotonic() < _log_block_after.get(host, 0.0):
        return
    _log_block_after[host] = monotonic() + BLOCK_LOG_SECONDS
    try:
        print(f"upstream block: {_block_report(url, sent, response)}")
    except Exception as error:
        print(f"upstream block: not readable: {type(error).__name__}")


def _check_status(status: int, *, waf_block: bool) -> None:
    if waf_block:
        raise _rate_limited("Upstream firewall blocked the request")
    if status != 200:
        raise AppError(
            status_code=status,
            code="UPSTREAM_REQUEST_FAILED",
            message="Failed to fetch data",
            details="Received non-200 response from upstream",
        )


class WorkerResponse:
    """The parts of ``httpx.Response`` the services read, for an answer fetched with the Worker's own ``fetch``."""

    def __init__(self, status_code: int, headers: dict[str, str], content: bytes, set_cookies: list[str]) -> None:
        self.status_code = status_code
        self.headers = headers  # names in lower case
        self.content = content
        self._set_cookies = set_cookies

    @property
    def text(self) -> str:
        return self.content.decode("utf-8", errors="replace")

    @property
    def cookies(self) -> dict[str, str]:
        pairs = (cookie.split(";", 1)[0].partition("=") for cookie in self._set_cookies)
        return {name.strip(): value.strip() for name, equals, value in pairs if equals}

    def json(self) -> Any:
        return jsonlib.loads(self.content)


def _encode(fields: dict[str, Any]) -> str:
    """Query and form fields written the way httpx writes them."""

    def text(value: Any) -> str:
        if value is None:
            return ""
        return str(value).lower() if isinstance(value, bool) else str(value)

    return urlencode({name: [text(item) for item in value] if isinstance(value, list | tuple) else text(value) for name, value in fields.items()}, doseq=True)


def _worker_fetch(
    method: str,
    url: str,
    headers: dict[str, str],
    *,
    json: Any = None,
    params: dict[str, Any] | None = None,
    data: dict[str, Any] | None = None,
    timeout: float = _TIMEOUT_SECONDS,
    follow_redirects: bool = True,
) -> WorkerResponse:
    """Send one request with the Worker's own ``fetch`` and take the body in one read.

    httpx would cost its import (see the top of this file) and then one suspend and resume of Python, with a timer, for
    every 4 KB of body: 600 of them for the Indonesian schedule, more than parsing it.
    """
    import js
    from pyodide.ffi import JsException, run_sync, to_js

    sent = {name.lower(): value for name, value in headers.items()}
    sent.setdefault("accept", "*/*")
    options: dict[str, Any] = {"method": method, "headers": sent, "signal": js.AbortSignal.timeout(int(timeout * 1000))}
    if not follow_redirects:
        options["redirect"] = "manual"
    if json is not None:
        options["body"] = jsonlib.dumps(json, ensure_ascii=False, separators=(",", ":"))
        sent.setdefault("content-type", "application/json")
    elif data:
        options["body"] = _encode(data)
        sent.setdefault("content-type", "application/x-www-form-urlencoded")
    if params:
        url = f"{url}?{_encode(params)}"

    try:
        response = run_sync(js.fetch(url, to_js(options, dict_converter=js.Object.fromEntries)))
        content = run_sync(response.arrayBuffer()).to_bytes()
    except JsException as exc:
        raise _unreachable(exc) from exc
    received = js.Object.fromEntries(response.headers).to_py()
    set_cookies = response.headers.getSetCookie().to_py() if "set-cookie" in received else []
    return WorkerResponse(response.status, received, content, set_cookies)


def _httpx_fetch(method: str, url: str, headers: dict[str, str], **kwargs: Any) -> httpx.Response:
    client = _get_client()
    from httpx import HTTPError

    try:
        return client.request(method, url, headers=headers, **kwargs)
    except HTTPError as exc:
        raise _unreachable(exc) from exc


def _fetch(
    method: str, url: str, headers: dict[str, str], *, visitor: dict[str, str] | None = None, **kwargs: Any
) -> httpx.Response | WorkerResponse:
    attempt: Callable[..., httpx.Response | WorkerResponse] = _worker_fetch if ON_WORKER else _httpx_fetch

    # Every request sent from a blocked address keeps the block going, so a blocked host gets none for a while.
    host = urlsplit(url).netloc
    if monotonic() < _paused_until.get(host, 0.0):
        raise _rate_limited("The upstream service blocked a recent request; not asking again yet")

    def blocked(response: httpx.Response | WorkerResponse) -> bool:
        return _is_waf_block(response.status_code, response.headers.get("content-type"))

    # Omit generated User-Agents on Workers. A live player call can supply a real one.
    if ON_WORKER or visitor is not None:
        headers = {name: value for name, value in headers.items() if name.lower() != "user-agent"}
    if visitor is not None:
        headers.update(visitor)
        # Never carry the player's token or visitor details to a redirect destination.
        kwargs["follow_redirects"] = False
    response = attempt(method, url, headers, **kwargs)
    if blocked(response):
        # One retry: on Workers the next request often leaves from another address.
        response = attempt(method, url, headers, **kwargs)
    if visitor is not None and 300 <= response.status_code < 400:
        raise AppError(status_code=502, code="UPSTREAM_REQUEST_FAILED", message="Failed to fetch data")
    if blocked(response):
        _paused_until[host] = monotonic() + BLOCK_PAUSE_SECONDS
        _log_block(url, headers, response)
    _check_status(response.status_code, waf_block=blocked(response))
    return response


def _json_body(response: httpx.Response | WorkerResponse) -> Any:
    try:
        return response.json()
    except ValueError as exc:
        raise AppError(status_code=502, code="UPSTREAM_INVALID_RESPONSE", message="Failed to fetch data", details="Invalid JSON from upstream") from exc


def _send(method: str, url: str, headers: dict[str, str], **kwargs: Any) -> Any:
    # Only game JSON and form requests pass here, never league pages or the collector's other sources.
    return wsrv_json(_json_body(_fetch(method, url, headers, visitor=get_player_headers(), **kwargs)))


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
) -> httpx.Response | WorkerResponse:
    """Fetch a page or fragment; the response is returned whole so callers can read cookies and text."""
    return _fetch(method, url, headers, data=payload)


def request_text(*, url: str, headers: dict[str, str]) -> str:
    """Fetch a page as text. Use ``request_page`` where cookies or headers are needed."""
    return _fetch("GET", url, headers).content.decode("utf-8", errors="replace")


def request_plain_json(*, url: str, headers: dict[str, str], timeout: float) -> Any:
    """GET JSON that is not game data: its image addresses are left as they are."""
    return _json_body(_fetch("GET", url, headers, timeout=timeout))
