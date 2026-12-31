from __future__ import annotations

from collections.abc import Callable
from typing import Any

from app.core.account_cache import account_cache
from app.core.http import request_form, request_json
from app.core.security import BaseUserPathProvider, UpstreamProvider

# The POST routes that only read. Every other POST (sign-in, logout, privacy) changes something and is always sent.
_READ_POSTS = frozenset({"user_info"})


def _token(headers: dict) -> str:
    return headers.get("x-token") or headers.get("authorization") or ""


def _cached(headers: dict, url: str, params: dict[str, Any], load: Callable[[], Any]) -> Any:
    """A read of the signed-in player's data, reused for a minute per account (`core/account_cache.py`)."""
    token = _token(headers)
    if not token:
        return load()
    question = (url, headers.get("x-lang"), tuple(sorted((name, str(value)) for name, value in params.items())))
    return account_cache.get(token, question, load)


def _changing(headers: dict, send: Callable[[], Any]) -> Any:
    """A call that changes the account: always sent, and what was kept for the account is dropped, even if it fails."""
    try:
        return send()
    finally:
        if token := _token(headers):
            account_cache.forget(token)


def fetch_user_post(route: str, headers: dict, payload: dict[str, Any]) -> Any:
    base_path = BaseUserPathProvider.get_base_url_path_auth()
    url = f"{base_path}/{UpstreamProvider.get(route)}"

    def send() -> Any:
        return request_form(method="POST", url=url, headers=headers, payload=payload)

    return _cached(headers, url, payload, send) if route in _READ_POSTS else _changing(headers, send)


def fetch_user_actgateway(route: str, headers: dict, params: dict[str, Any], suffix: str = "") -> Any:
    base_path = BaseUserPathProvider.get_base_url_path_stats()
    url = f"{base_path}/{UpstreamProvider.get(route)}{suffix}"
    return _cached(headers, url, params, lambda: request_json(method="GET", url=url, headers=headers, params=params))


def fetch_user_actgateway_post(route: str, headers: dict, params: dict[str, Any], suffix: str = "") -> Any:
    base_path = BaseUserPathProvider.get_base_url_path_stats()
    url = f"{base_path}/{UpstreamProvider.get(route)}{suffix}"
    return _changing(headers, lambda: request_json(method="POST", url=url, headers=headers, params=params))
