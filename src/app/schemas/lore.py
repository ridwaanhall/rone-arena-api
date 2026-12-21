from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict


class LoreResponse(BaseModel):
    """Every lore answer: `data` is a page of `records` for a list, one object for a detail."""

    model_config = ConfigDict(extra="allow")

    code: int
    message: str | None = None
    data: dict[str, Any] | None = None
