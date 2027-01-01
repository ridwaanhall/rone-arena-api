from __future__ import annotations

from contextvars import ContextVar, Token
from ipaddress import IPv4Address, ip_address

from fastapi import Request

from app.core import config

_client_ip_ctx: ContextVar[str | None] = ContextVar("client_ip", default=None)
_player_headers: ContextVar[dict[str, str] | None] = ContextVar("player_headers", default=None)
# Cloudflare's geolocation of the visitor (request.cf), set per request by the
# Worker entry point. None off the Worker.
_edge_geo_ctx: ContextVar[dict[str, str | None] | None] = ContextVar("edge_geo", default=None)


def _normalize_ip_candidate(raw_value: str) -> str | None:
    value = raw_value.strip()
    if not value or value.lower() == "unknown":
        return None

    # RFC 7239 Forwarded values can include quoted values and optional ports.
    if value.startswith('"') and value.endswith('"'):
        value = value[1:-1].strip()

    if value.startswith("[") and "]" in value:
        value = value[1:value.index("]")]
    elif value.count(":") == 1:
        host, maybe_port = value.rsplit(":", 1)
        if maybe_port.isdigit():
            value = host

    try:
        ip_address(value)
    except ValueError:
        return None
    return value


def _parse_forwarded_header(forwarded_value: str) -> str | None:
    for entry in forwarded_value.split(","):
        for part in entry.split(";"):
            key, sep, value = part.partition("=")
            if sep and key.strip().lower() == "for":
                parsed = _normalize_ip_candidate(value)
                if parsed:
                    return parsed
    return None


def _is_public_ip(value: str) -> bool:
    parsed = ip_address(value)
    return not (
        parsed.is_private
        or parsed.is_loopback
        or parsed.is_link_local
        or parsed.is_multicast
        or parsed.is_reserved
        or parsed.is_unspecified
    )


def _select_best_ip(candidates: list[str], public_only: bool) -> str | None:
    if not candidates:
        return None
    if not public_only:
        return candidates[0]

    for candidate in candidates:
        if _is_public_ip(candidate):
            return candidate
    return None


def extract_client_ip(request: Request, *, public_only: bool = False) -> str | None:
    # Set by Cloudflare to the visitor's address; on Workers the ASGI scope has no client.
    cf_connecting_ip = request.headers.get("cf-connecting-ip")
    if cf_connecting_ip:
        parsed = _normalize_ip_candidate(cf_connecting_ip)
        if parsed and (not public_only or _is_public_ip(parsed)):
            return parsed

    candidates: list[str] = []

    x_forwarded_for = request.headers.get("x-forwarded-for")
    if x_forwarded_for:
        for item in x_forwarded_for.split(","):
            parsed = _normalize_ip_candidate(item)
            if parsed:
                candidates.append(parsed)

    selected = _select_best_ip(candidates, public_only)
    if selected:
        return selected

    forwarded = request.headers.get("forwarded")
    if forwarded:
        parsed = _parse_forwarded_header(forwarded)
        if parsed:
            if not public_only or _is_public_ip(parsed):
                return parsed

    x_real_ip = request.headers.get("x-real-ip")
    if x_real_ip:
        parsed = _normalize_ip_candidate(x_real_ip)
        if parsed:
            if not public_only or _is_public_ip(parsed):
                return parsed

    if request.client and request.client.host:
        parsed = _normalize_ip_candidate(request.client.host)
        if parsed:
            if not public_only or _is_public_ip(parsed):
                return parsed

    return None


async def bind_client_ip(request: Request) -> None:
    """Remember the caller's address for this request (`get_bound_client_ip`).

    Every request runs in its own task with its own copy of the context, so the value ends with the request and needs
    no reset. Not a ``yield`` dependency on purpose: FastAPI wraps those in an anyio cancel scope, which loads anyio's
    asyncio backend, about 0.12 s of CPU on the first request of every Worker copy (see `core/http.py`). It has to be
    ``async``: a plain function would run in a thread, where setting a ContextVar does not reach the route.
    """
    # Shared collector answers never belong to a player, even if the binding added an IP.
    _client_ip_ctx.set(None if config.IS_READER else extract_client_ip(request, public_only=True))


def get_bound_client_ip() -> str | None:
    return _client_ip_ctx.get()


async def bind_player_headers(request: Request) -> None:
    """Only the private reader can trust the public Worker's account of the connecting address."""
    if not config.IS_READER:
        _player_headers.set(None)
        return

    headers: dict[str, str] = {}
    raw = request.headers.get("x-rone-client-ip", "")
    try:
        address = ip_address(raw)
    except ValueError:
        pass
    else:
        # Cross-zone Worker requests can carry Cloudflare's shared Worker address.
        if "%" not in raw and address.is_global and _is_public_ip(raw) and str(address) != "2a06:98c0:3600::103":
            headers["X-Forwarded-For"] = str(address)
    for name, limit in (("User-Agent", 512), ("Accept-Language", 256)):
        value = request.headers.get(name, "").strip()
        if value and len(value) <= limit and value.isascii() and value.isprintable():
            headers[name] = value
    _player_headers.set(headers)


def get_player_headers() -> dict[str, str] | None:
    return _player_headers.get()


def set_edge_geo(geo: dict[str, str | None] | None) -> Token:
    return _edge_geo_ctx.set(geo)


def reset_edge_geo(token: Token) -> None:
    _edge_geo_ctx.reset(token)


def get_edge_geo() -> dict[str, str | None] | None:
    return _edge_geo_ctx.get()


def as_ipv4(value: str) -> str | None:
    """The IPv4 form of an address, including one embedded in IPv6 (mapped or 6to4)."""
    parsed = ip_address(value)
    if isinstance(parsed, IPv4Address):
        return value
    embedded = parsed.ipv4_mapped or parsed.sixtofour
    return str(embedded) if embedded else None
