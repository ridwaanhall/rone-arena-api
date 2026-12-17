from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict


class NewsCollectionData(BaseModel):
    model_config = ConfigDict(extra="allow")

    records: list[dict[str, Any]] | None = None
    total: int | None = None


class NewsCollectionResponse(BaseModel):
    model_config = ConfigDict(extra="allow")

    code: int
    message: str | None = None
    data: NewsCollectionData | dict[str, Any] | None = None
    traceID: str | None = None
