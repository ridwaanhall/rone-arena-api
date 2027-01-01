from __future__ import annotations

import json
import sys
from types import ModuleType, SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core import config
from app.core import http as upstream
from app.core.exceptions import AppError

WAF_PAGE = httpx.Response(405, headers={"content-type": "text/html; charset=utf-8"}, text="<title>405</title>")


def _client_answering(*responses: httpx.Response) -> tuple[httpx.Client, list[int]]:
    calls: list[int] = []
    queue = list(responses)

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return queue.pop(0) if len(queue) > 1 else queue[0]

    return httpx.Client(transport=httpx.MockTransport(handler)), calls


def test_waf_block_is_retried_once(monkeypatch) -> None:
    client, calls = _client_answering(WAF_PAGE, httpx.Response(200, json={"code": 0}))
    monkeypatch.setattr(upstream, "_get_client", lambda: client)

    assert upstream.request_json(method="POST", url="https://upstream.test/x", headers={}) == {"code": 0}
    assert len(calls) == 2


def test_persistent_waf_block_is_reported_as_rate_limited(monkeypatch) -> None:
    client, calls = _client_answering(WAF_PAGE)
    monkeypatch.setattr(upstream, "_get_client", lambda: client)

    with pytest.raises(AppError) as caught:
        upstream.request_json(method="POST", url="https://upstream.test/x", headers={})

    assert caught.value.status_code == 429
    assert caught.value.code == "UPSTREAM_RATE_LIMITED"
    assert len(calls) == 2


def test_json_405_is_not_treated_as_a_waf_block(monkeypatch) -> None:
    client, calls = _client_answering(httpx.Response(405, json={"error": "nope"}))
    monkeypatch.setattr(upstream, "_get_client", lambda: client)

    with pytest.raises(AppError) as caught:
        upstream.request_json(method="GET", url="https://upstream.test/x", headers={})

    assert caught.value.status_code == 405
    assert len(calls) == 1


def test_request_page_returns_the_response_for_html_and_cookie_access(monkeypatch) -> None:
    client, _ = _client_answering(httpx.Response(200, headers={"set-cookie": "session=abc"}, text="<html>ok</html>"))
    monkeypatch.setattr(upstream, "_get_client", lambda: client)

    response = upstream.request_page(method="GET", url="https://upstream.test/page", headers={})

    assert response.text == "<html>ok</html>"
    assert response.headers["set-cookie"] == "session=abc"


def test_request_page_shares_the_waf_retry_and_error_mapping(monkeypatch) -> None:
    client, calls = _client_answering(WAF_PAGE, httpx.Response(200, text="<html></html>"))
    monkeypatch.setattr(upstream, "_get_client", lambda: client)
    assert upstream.request_page(method="GET", url="https://upstream.test/page", headers={}).text == "<html></html>"
    assert len(calls) == 2

    client, _ = _client_answering(httpx.Response(404, text="missing"))
    monkeypatch.setattr(upstream, "_get_client", lambda: client)
    with pytest.raises(AppError) as caught:
        upstream.request_page(method="GET", url="https://upstream.test/page", headers={})
    assert caught.value.status_code == 404


# ---- request_text: a whole page as text, read in one go on the Worker

PAGE = "<html>Pekan 1 \u2010 M\u00fc</html>"


def test_request_text_uses_the_pooled_client_off_the_worker(monkeypatch) -> None:
    client, calls = _client_answering(WAF_PAGE, httpx.Response(200, content=PAGE.encode()))
    monkeypatch.setattr(upstream, "_get_client", lambda: client)

    assert upstream.request_text(url="https://upstream.test/page", headers={}) == PAGE
    assert len(calls) == 2


class _JsException(Exception):
    pass


class _JsHeaders(dict):
    """What the Worker's ``Headers`` answers: names in lower case, cookies apart."""

    def to_py(self) -> dict[str, str]:
        return dict(self)

    def getSetCookie(self):  # noqa: N802 - the JavaScript name
        return SimpleNamespace(to_py=lambda: self["set-cookie"].split("\n"))


def _on_the_worker(monkeypatch, *answers) -> list[SimpleNamespace]:
    """Pretend to run in Pyodide: a JavaScript ``fetch`` that gives ``answers`` in turn, and no httpx."""
    upstream.clear_blocks()  # each stand-in server starts unblocked
    calls: list[SimpleNamespace] = []
    queue = list(answers)

    def fetch(url, options):
        calls.append(SimpleNamespace(url=url, **options))
        answer = queue.pop(0) if len(queue) > 1 else queue[0]
        if isinstance(answer, Exception):
            raise answer
        status, headers, body = answer
        return SimpleNamespace(
            status=status,
            headers=_JsHeaders({"content-type": headers} if isinstance(headers, str) else headers),
            arrayBuffer=lambda: SimpleNamespace(to_bytes=lambda: body),
        )

    js = ModuleType("js")
    js.fetch = fetch
    js.Object = SimpleNamespace(fromEntries=lambda entries: entries)
    js.AbortSignal = SimpleNamespace(timeout=lambda ms: f"timeout {ms}")
    ffi = ModuleType("pyodide.ffi")
    ffi.JsException = _JsException
    ffi.run_sync = lambda value: value
    ffi.to_js = lambda value, dict_converter: value
    monkeypatch.setitem(sys.modules, "js", js)
    monkeypatch.setitem(sys.modules, "pyodide", ModuleType("pyodide"))
    monkeypatch.setitem(sys.modules, "pyodide.ffi", ffi)
    monkeypatch.setattr(upstream, "ON_WORKER", True)
    monkeypatch.setattr(upstream, "_get_client", lambda: pytest.fail("httpx must not be loaded"))
    return calls


def test_request_text_on_the_worker_reads_the_page_in_one_go_without_httpx(monkeypatch) -> None:
    calls = _on_the_worker(monkeypatch, (200, "text/html; charset=utf-8", PAGE.encode()))

    assert upstream.request_text(url="https://upstream.test/page", headers={"User-Agent": "x", "Referer": "y"}) == PAGE
    # As with httpx's own Workers transport, no User-Agent is sent.
    assert [vars(call) for call in calls] == [
        {"url": "https://upstream.test/page", "method": "GET", "headers": {"referer": "y", "accept": "*/*"}, "signal": "timeout 30000"}
    ]


@pytest.fixture
def player_reader(monkeypatch):
    from app.reader import app
    from app.services import user

    monkeypatch.setattr(config, "IS_READER", True)
    monkeypatch.setattr(config, "USE_GAME_SERVER", False)
    monkeypatch.setattr(user.BaseUserPathProvider, "get_base_url_path_auth", lambda: "https://auth.test")
    monkeypatch.setattr(user.BaseUserPathProvider, "get_base_url_path_stats", lambda: "https://stats.test")
    monkeypatch.setattr(user.UpstreamProvider, "get", lambda route: route)
    with TestClient(app, headers={"x-rone-game-server": "on"}) as client:
        yield client


def test_live_game_requests_forward_only_this_visitors_details(monkeypatch, player_reader) -> None:
    calls = _on_the_worker(
        monkeypatch,
        (200, "application/json", b'{"code":0,"data":"","msg":"ok"}'),
        (200, "application/json", b'{"code":0,"data":{},"message":"Success"}'),
    )
    headers = {
        "x-rone-client-ip": "36.80.5.9", "user-agent": "PlayerApp/1", "accept-language": "id-ID,en;q=0.8",
        "x-forwarded-for": "8.8.8.8", "cookie": "session=private", "x-api-key": "private", "x-token": "made-up",
    }
    response = player_reader.post("/api/user/auth/send-vc", headers=headers, json={"role_id": 1234567890, "zone_id": 1234})
    assert response.status_code == 200
    first = calls[0].headers
    assert first["x-forwarded-for"] == "36.80.5.9"
    assert first["user-agent"] == "PlayerApp/1" and first["accept-language"] == "id-ID,en;q=0.8"
    assert not {"x-rone-client-ip", "cookie", "x-api-key", "authorization", "x-token"} & first.keys()

    second = {"x-rone-client-ip": "2400:9800:61:9d1b::1", "authorization": "Bearer player-token", "user-agent": "PlayerApp/2"}
    assert player_reader.get("/api/user/stats?lang=en", headers=second).status_code == 200
    assert calls[1].headers["x-forwarded-for"] == second["x-rone-client-ip"]
    assert calls[1].headers["user-agent"] == "PlayerApp/2"
    assert "accept-language" not in calls[1].headers
    assert calls[1].headers["x-token"] == "player-token" and calls[1].headers["x-lang"] == "en"
    assert all(call.redirect == "manual" for call in calls)
    assert player_reader.get("/api/user/stats?lang=en", headers=second).status_code == 200
    assert len(calls) == 2


@pytest.mark.parametrize("ip", ["", "10.0.0.1", "100.64.0.2", "8.8.8.8, 1.1.1.1", "2606:4700::1%eth0", "2a06:98c0:3600::103"])
def test_unusable_address_never_falls_back_to_forwarded_headers(monkeypatch, player_reader, ip) -> None:
    calls = _on_the_worker(monkeypatch, (200, "application/json", b'{"code":0,"data":"","msg":"ok"}'))
    headers = {
        "x-rone-client-ip": ip, "cf-connecting-ip": "8.8.8.8", "x-real-ip": "8.8.8.8", "forwarded": "for=8.8.8.8",
        "x-forwarded-for": "8.8.8.8", "user-agent": "x" * 513, "accept-language": "a" * 257, "authorization": "Bearer player-token",
    }
    assert player_reader.get("/api/user/info", headers=headers).status_code == 200
    assert not {"x-forwarded-for", "user-agent", "accept-language"} & calls[0].headers.keys()


def test_player_redirect_cannot_resend_visitor_details(monkeypatch, player_reader) -> None:
    calls = _on_the_worker(monkeypatch, (307, {"location": "https://other.test/"}, b""))
    response = player_reader.get("/api/user/info", headers={"x-rone-client-ip": "36.80.5.9", "authorization": "Bearer player-token"})
    assert response.status_code == 502
    assert len(calls) == 1 and calls[0].redirect == "manual"


def test_public_app_cannot_trust_private_visitor_headers(monkeypatch, player_reader) -> None:
    monkeypatch.setattr(config, "IS_READER", False)
    monkeypatch.setattr(config, "USE_GAME_SERVER", True)
    calls = _on_the_worker(monkeypatch, (200, "application/json", b'{"code":0,"data":"","msg":"ok"}'))
    headers = {"x-rone-client-ip": "36.80.5.9", "user-agent": "PlayerApp/1", "accept-language": "id-ID", "authorization": "Bearer player-token"}
    assert player_reader.get("/api/user/info", headers=headers).status_code == 200
    assert not {"x-forwarded-for", "user-agent", "accept-language"} & calls[0].headers.keys()


def test_request_text_on_the_worker_shares_the_waf_retry_and_error_mapping(monkeypatch) -> None:
    blocked = (405, "text/html; charset=utf-8", b"<title>405</title>")
    calls = _on_the_worker(monkeypatch, blocked, (200, "text/html", b"ok"))
    assert upstream.request_text(url="https://upstream.test/page", headers={}) == "ok"
    assert len(calls) == 2

    for answer, status, code in (
        (blocked, 429, "UPSTREAM_RATE_LIMITED"),
        ((404, "text/html", b"missing"), 404, "UPSTREAM_REQUEST_FAILED"),
        (_JsException("network lost"), 502, "UPSTREAM_REQUEST_FAILED"),
    ):
        _on_the_worker(monkeypatch, answer)
        with pytest.raises(AppError) as caught:
            upstream.request_text(url="https://upstream.test/page", headers={})
        assert (caught.value.status_code, caught.value.code) == (status, code)


# ---- every other request on the Worker: the same bytes httpx sends, without httpx

NASTY = {"text": "Miya & \u00fc/\u65e5?=+ %", "none": None, "yes": True, "no": False, "number": 1.5, "many": ["a b", 2, None], "empty": ""}


@pytest.mark.parametrize(
    ("send", "httpx_arguments"),
    [
        (lambda: upstream.request_json(method="POST", url="https://upstream.test/x", headers={}, payload={"filters": [NASTY]}), ("POST", {"json": {"filters": [NASTY]}})),
        (lambda: upstream.request_json(method="POST", url="https://upstream.test/x", headers={"Content-Type": "application/json; own"}, payload={}), ("POST", {"json": {}, "headers": {"content-type": "application/json; own"}})),
        (lambda: upstream.request_json(method="GET", url="https://upstream.test/x", headers={}, params=NASTY), ("GET", {"params": NASTY})),
        (lambda: upstream.request_form(method="POST", url="https://upstream.test/x", headers={}, payload=NASTY), ("POST", {"data": NASTY})),
        (lambda: upstream.request_form(method="GET", url="https://upstream.test/x", headers={}, payload=NASTY), ("GET", {})),
        (lambda: upstream.request_page(method="POST", url="https://upstream.test/x", headers={}, payload={"_token": "a+b"}), ("POST", {"data": {"_token": "a+b"}})),
    ],
)
def test_the_worker_sends_what_httpx_would(monkeypatch, send, httpx_arguments) -> None:
    calls = _on_the_worker(monkeypatch, (200, "application/json", b"{}"))
    send()

    method, arguments = httpx_arguments
    expected = httpx.Request(method, "https://upstream.test/x", **arguments)
    (call,) = calls
    assert (call.method, call.url) == (expected.method, str(expected.url))
    assert getattr(call, "body", "").encode() == expected.content
    assert call.headers.get("content-type") == expected.headers.get("content-type")


def test_the_worker_answers_json_and_reports_bad_json(monkeypatch) -> None:
    _on_the_worker(monkeypatch, (200, "application/json", '{"name": "\u65e5"}'.encode()))
    assert upstream.request_json(method="POST", url="https://upstream.test/x", headers={}, payload={}) == {"name": "\u65e5"}

    _on_the_worker(monkeypatch, (200, "text/html", b"<html>"))
    with pytest.raises(AppError) as caught:
        upstream.request_json(method="POST", url="https://upstream.test/x", headers={}, payload={})
    assert (caught.value.status_code, caught.value.code) == (502, "UPSTREAM_INVALID_RESPONSE")


def test_the_worker_keeps_a_page_s_type_and_cookies(monkeypatch) -> None:
    # The Philippine match page's session goes back with its item sequence requests.
    headers = {"content-type": "text/html", "set-cookie": "XSRF-TOKEN=abc%3D; expires=Tue, 22 Dec 2026 10:00:00 GMT; path=/\nsession=x=y; httponly"}
    _on_the_worker(monkeypatch, (200, headers, PAGE.encode()))

    page = upstream.request_page(method="GET", url="https://upstream.test/page", headers={})

    assert page.text == PAGE
    assert page.content == PAGE.encode()
    assert page.headers.get("content-type", "image/png") == "text/html"
    assert page.cookies == {"XSRF-TOKEN": "abc%3D", "session": "x=y"}


# ---- while the game's server blocks us, it is left alone


def test_a_blocked_host_is_not_called_again_for_a_minute(monkeypatch) -> None:
    now = [1000.0]
    monkeypatch.setattr(upstream, "monotonic", lambda: now[0])
    client, calls = _client_answering(WAF_PAGE)
    monkeypatch.setattr(upstream, "_get_client", lambda: client)

    for path in ("x", "y", "z"):
        with pytest.raises(AppError) as caught:
            upstream.request_json(method="GET", url=f"https://upstream.test/{path}", headers={})
        assert (caught.value.status_code, caught.value.code) == (429, "UPSTREAM_RATE_LIMITED")
    assert len(calls) == 2  # the first request and its one retry, nothing after

    now[0] += 61
    with pytest.raises(AppError):
        upstream.request_json(method="GET", url="https://upstream.test/x", headers={})
    assert len(calls) == 4


def test_a_plain_429_reaches_only_the_caller_who_got_it(monkeypatch) -> None:
    # It may be about one account (too many sign-in codes), so it must not stop everyone else's requests.
    client, calls = _client_answering(httpx.Response(429, json={}), httpx.Response(200, json={"code": 0}))
    monkeypatch.setattr(upstream, "_get_client", lambda: client)

    with pytest.raises(AppError) as caught:
        upstream.request_json(method="GET", url="https://upstream.test/x", headers={})
    assert caught.value.status_code == 429
    assert upstream.request_json(method="GET", url="https://upstream.test/x", headers={}) == {"code": 0}
    assert len(calls) == 2


def test_a_block_on_one_host_leaves_the_others_open(monkeypatch) -> None:
    client, _ = _client_answering(WAF_PAGE, WAF_PAGE, httpx.Response(200, json={"code": 0}))
    monkeypatch.setattr(upstream, "_get_client", lambda: client)

    with pytest.raises(AppError):
        upstream.request_json(method="GET", url="https://upstream.test/x", headers={})
    assert upstream.request_json(method="GET", url="https://other.test/x", headers={}) == {"code": 0}


def test_a_block_that_the_retry_gets_past_pauses_nothing(monkeypatch) -> None:
    client, calls = _client_answering(WAF_PAGE, httpx.Response(200, json={"code": 0}))
    monkeypatch.setattr(upstream, "_get_client", lambda: client)

    for _ in range(2):
        assert upstream.request_json(method="GET", url="https://upstream.test/x", headers={}) == {"code": 0}
    assert len(calls) == 3


# ---- what the firewall's block page says is logged, without anything private


def _refusal(text: str, **headers: str) -> httpx.Response:
    return httpx.Response(405, headers={"content-type": "text/html", **headers}, text=text)


def _logged(monkeypatch, capsys, page: httpx.Response, *, url: str = "https://upstream.test/x", headers: dict | None = None) -> dict:
    client, _ = _client_answering(page)
    monkeypatch.setattr(upstream, "_get_client", lambda: client)
    with pytest.raises(AppError):
        upstream.request_json(method="GET", url=url, headers=headers or {})
    (line,) = [line for line in capsys.readouterr().out.splitlines() if line.startswith("upstream block: ")]
    return json.loads(line.removeprefix("upstream block: "))


def test_a_block_page_is_logged_with_its_status_headers_and_text(monkeypatch, capsys) -> None:
    page = _refusal("<html><style>p {}</style><p>Blocked</p>\n\n<!-- event_id: abc123 --></html>", **{"eagleeye-traceid": "t-1"})

    entry = _logged(monkeypatch, capsys, page)

    assert entry["status"] == 405
    assert entry["headers"]["eagleeye-traceid"] == "t-1"
    assert entry["page"] == "<html><p>Blocked</p> <!-- event_id: abc123 --></html>"
    assert entry["time"].endswith("+00:00")
    assert len(entry["host"]) == 12


def test_a_logged_block_page_holds_nothing_private(monkeypatch, capsys) -> None:
    page = _refusal(
        "upstream.test /secret/path?role=42 from 203.0.113.9 with tok-en-1 by 198.51.100.7 https%3A%2F%2Fupstream.test%2Fsecret%2Fpath",
        **{"set-cookie": "session=abc", "x-echo": "tok-en-1 PlayerApp/1 id-ID", "location": "https://upstream.test/secret/path"},
    )
    sent = {"X-Forwarded-For": "203.0.113.9", "x-token": "tok-en-1", "authorization": "tok-en-1", "User-Agent": "PlayerApp/1", "Accept-Language": "id-ID"}

    entry = _logged(monkeypatch, capsys, page, url="https://upstream.test/secret/path?role=42", headers=sent)

    text = json.dumps(entry)
    assert "PlayerApp" not in text and "id-ID" not in text
    for private in ("upstream.test", "/secret/path", "secret%2Fpath", "role=42", "203.0.113.9", "tok-en-1", "session=abc"):
        assert private not in text
    assert "198.51.100.7" in text  # our own server's address, the one the firewall names


def test_a_long_block_page_is_cut_but_keeps_both_ends(monkeypatch, capsys) -> None:
    entry = _logged(monkeypatch, capsys, _refusal("start " + "x" * 50_000 + " trace-id-at-the-end"))
    assert len(entry["page"]) < 3_100
    assert entry["page"].startswith("start")
    assert entry["page"].endswith("trace-id-at-the-end")


def test_a_block_is_logged_once_an_hour_per_host(monkeypatch, capsys) -> None:
    now = [1000.0]
    monkeypatch.setattr(upstream, "monotonic", lambda: now[0])
    client, _ = _client_answering(WAF_PAGE)
    monkeypatch.setattr(upstream, "_get_client", lambda: client)

    def refused() -> int:
        with pytest.raises(AppError):
            upstream.request_json(method="GET", url="https://upstream.test/x", headers={})
        return capsys.readouterr().out.count("upstream block: ")

    counts = []
    for wait in (0, 61, 3600):
        now[0] += wait
        counts.append(refused())
    assert counts == [1, 0, 1]


def test_a_page_that_cannot_be_logged_changes_nothing_for_the_caller(monkeypatch) -> None:
    client, _ = _client_answering(WAF_PAGE)
    monkeypatch.setattr(upstream, "_get_client", lambda: client)
    monkeypatch.setattr(upstream, "_block_report", lambda *_: 1 / 0)

    with pytest.raises(AppError) as caught:
        upstream.request_json(method="GET", url="https://upstream.test/x", headers={})
    assert caught.value.code == "UPSTREAM_RATE_LIMITED"


def test_the_worker_logs_a_block_page_too(monkeypatch, capsys) -> None:
    _on_the_worker(monkeypatch, (405, "text/html", b"<p>Blocked</p>"))
    with pytest.raises(AppError):
        upstream.request_text(url="https://upstream.test/x", headers={})
    assert '"page": "<p>Blocked</p>"' in capsys.readouterr().out
