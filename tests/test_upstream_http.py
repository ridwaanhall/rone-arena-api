from __future__ import annotations

import sys
from types import ModuleType, SimpleNamespace

import httpx
import pytest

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


def _on_the_worker(monkeypatch, *answers) -> list[SimpleNamespace]:
    """Pretend to run in Pyodide: a JavaScript ``fetch`` that gives ``answers`` in turn, and no httpx."""
    calls: list[SimpleNamespace] = []
    queue = list(answers)

    def fetch(url, options):
        calls.append(SimpleNamespace(url=url, **options))
        answer = queue.pop(0) if len(queue) > 1 else queue[0]
        if isinstance(answer, Exception):
            raise answer
        status, content_type, body = answer
        return SimpleNamespace(
            status=status,
            headers=SimpleNamespace(get=lambda name: content_type if name == "content-type" else None),
            arrayBuffer=lambda: SimpleNamespace(to_bytes=lambda: body),
        )

    js = ModuleType("js")
    js.fetch = fetch
    js.Object = SimpleNamespace(fromEntries=dict)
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
    assert [(call.url, call.headers, call.signal) for call in calls] == [("https://upstream.test/page", {"Referer": "y"}, "timeout 30000")]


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
