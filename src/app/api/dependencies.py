from __future__ import annotations

from typing import Annotated, cast

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core import config
from app.core.config import (
    ALTERNATIVE_ENDPOINT_URL,
    API_STATUS_MESSAGES,
    IS_AVAILABLE,
    SERVICE_STATUS_KEY,
)
from app.core.exceptions import AppError
from app.core.http import UpstreamHeaderBuilder
from app.core.origin_lock import from_worker


user_bearer = HTTPBearer(auto_error=False)


def service_unavailable_error() -> AppError:
    """The 503 returned for every API call while the service is restricted."""
    status_info = API_STATUS_MESSAGES[SERVICE_STATUS_KEY]
    details: dict[str, object] = {
        "available_endpoints": status_info["available_endpoints"],
    }
    # Only high traffic has somewhere else to send callers; during maintenance
    # the alternative host is down for the same reason. Keyed off the effective
    # status so that maintenance still wins when both flags are set.
    if SERVICE_STATUS_KEY == "limited":
        details["alternative_endpoint"] = ALTERNATIVE_ENDPOINT_URL

    return AppError(
        status_code=503,
        code="SERVICE_UNAVAILABLE",
        message=cast(str, status_info["message"]),
        details=details,
    )


def require_api_available() -> None:
    if not IS_AVAILABLE:
        raise service_unavailable_error()


def require_game_server(request: Request) -> None:
    """Stop a player endpoint before it calls the game's server, unless ``USE_GAME_SERVER`` or the admin's switch is on.

    The public Worker reads the switch and says so in a header, which counts only next to the Worker's own key.
    """
    switched_on = request.headers.get("x-rone-game-server") == "on" and from_worker(request.scope)
    if not config.USE_GAME_SERVER and not switched_on:
        raise AppError(
            status_code=503,
            code="USER_ENDPOINT_NOT_AVAILABLE",
            message="Player endpoints are not available right now.",
            details="Sign-in, profile, matches and friends are turned off. Other endpoints are not affected.",
        )


def require_user_jwt(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(user_bearer)],
) -> str:
    if credentials and credentials.credentials:
        return UpstreamHeaderBuilder.normalize_auth_token(credentials.credentials)

    raise AppError(
        status_code=401,
        code="UNAUTHORIZED",
        message="Authorization header is required",
        details="Provide Authorization: Bearer <jwt>.",
    )


# The caller's JWT, taken from ``Authorization: Bearer <jwt>``.
UserJwt = Annotated[str, Depends(require_user_jwt)]
