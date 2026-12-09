from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class RawData(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: UUID = Field(default_factory=uuid4)
    filename: str
    content_hash: str
    size: int = Field(ge=0)
    version: int = Field(default=1, ge=1)
    previous_version_id: UUID | None = None
    created_at: datetime = Field(default_factory=utc_now)
    deleted_at: datetime | None = None

