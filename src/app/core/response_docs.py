"""The public gateway and FastAPI share one error envelope in ReDoc and Swagger."""
from typing import Any

ERRORS = {
    400: ("BAD_REQUEST", "The request address or body is malformed."),
    401: ("INVALID_API_KEY", "Supply a valid API key."),
    403: ("APP_PAUSED", "The app is paused or access is restricted."),
    404: ("RESOURCE_NOT_FOUND", "The requested resource was not found."),
    405: ("METHOD_NOT_ALLOWED", "Use a method listed in Allow."),
    413: ("BODY_TOO_LARGE", "Reduce the request body size."),
    422: ("VALIDATION_ERROR", "Validation failed."),
    429: ("DAILY_LIMIT_REACHED", "The request allowance has been reached."),
    500: ("INTERNAL_SERVER_ERROR", "The service could not process the request."),
    502: ("UPSTREAM_INVALID_RESPONSE", "The source returned unusable or incomplete data."),
    503: ("DATA_NOT_COLLECTED", "No saved answer is available for these parameters yet."),
    504: ("UPSTREAM_TIMEOUT", "The data source did not respond in time."),
}


def document_responses(spec: dict[str, Any]) -> None:
    components = spec.setdefault("components", {})
    components.setdefault("schemas", {})["ArenaError"] = {
        "type": "object",
        "required": ["status", "code", "message", "timestamp"],
        "properties": {
            "status": {"type": "string", "enum": ["error"]},
            "code": {"type": "string", "description": "Stable identifier for application logic."},
            "message": {"type": "string"},
            "timestamp": {"type": "string", "format": "date-time"},
            "support": {"type": "object", "additionalProperties": {"type": "string"}},
            "details": {"description": "Optional validation issues or safe context."},
        },
    }
    components.setdefault("headers", {})["FetchedAt"] = {
        "description": "UTC time of the saved data. It stays the same on cache hits and can predate this request.",
        "schema": {"type": "string", "format": "date-time"},
        "example": "2027-01-01T16:32:39.856Z",
    }
    responses = components.setdefault("responses", {})
    for status, (code, message) in ERRORS.items():
        item = responses[f"Error{status}"] = {
            "description": message,
            "content": {"application/json": {
                "schema": {"$ref": "#/components/schemas/ArenaError"},
                "example": {"status": "error", "code": code, "message": message, "timestamp": "2027-01-01T16:34:00Z"},
            }},
        }
        if status in (429, 503):
            item["headers"] = {"Retry-After": {"description": "Seconds to wait, when known.", "schema": {"type": "integer"}}}
        if status == 405:
            item["headers"] = {"Allow": {"schema": {"type": "string"}}}

    for path, operations in spec["paths"].items():
        if not path.startswith("/api/"):
            continue
        for method, operation in operations.items():
            if method not in ("get", "post", "put", "patch", "delete"):
                continue
            documented = operation["responses"]
            cached = method == "get" and path.startswith(("/api/heroes", "/api/academy/", "/api/esports/"))
            if cached and "200" in documented:
                headers = {
                    "X-Rone-Fetched-At": {"$ref": "#/components/headers/FetchedAt"},
                    "ETag": {"schema": {"type": "string"}, "description": "Send back in If-None-Match to revalidate."},
                }
                documented["200"].setdefault("headers", {}).update(headers)
                documented["304"] = {"description": "The cached representation is unchanged. No body.", "headers": headers}
            for status in ERRORS:
                if (status == 413 and method == "get") or (status == 422 and not (operation.get("parameters") or operation.get("requestBody"))):
                    continue
                key = str(status)
                if key in documented and status != 422:
                    # Keep more specific responses, including retired rating subjects.
                    media = documented[key].get("content", {}).get("application/json")
                    if media is not None:
                        media.setdefault("schema", {"$ref": "#/components/schemas/ArenaError"})
                    continue
                documented[key] = {"$ref": f"#/components/responses/Error{status}"}
