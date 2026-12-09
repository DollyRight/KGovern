from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field

ArchiveStatus = Literal["pending_archive", "archived"]
ParseStatus = Literal["pending", "parsing", "parsed", "unparsed", "failed"]
UploadSessionStatus = Literal["in_progress", "completed", "aborted"]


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
    department_id: str | None = None
    business_object_id: str | None = None
    archive_status: ArchiveStatus = "pending_archive"
    parse_status: ParseStatus = "pending"
    declared_media_type: str | None = None
    detected_media_type: str | None = None
    uploader_id: str | None = None


class OwnershipChangeRecord(BaseModel):
    raw_data_id: UUID
    previous_business_object_id: str | None = None
    new_business_object_id: str
    previous_department_id: str | None = None
    new_department_id: str | None = None
    actor_id: str
    reason: str = ""
    changed_at: datetime = Field(default_factory=utc_now)


class ResumableUploadSession(BaseModel):
    session_id: UUID = Field(default_factory=uuid4)
    filename: str
    total_size: int = Field(ge=0)
    total_chunks: int = Field(ge=1)
    uploaded_chunks: list[int] = Field(default_factory=list)
    status: UploadSessionStatus = "in_progress"
    department_id: str | None = None
    business_object_id: str | None = None
    declared_media_type: str | None = None
    uploader_id: str | None = None
    overwrite: bool = False
    raw_data_id: UUID | None = None
    created_at: datetime = Field(default_factory=utc_now)

