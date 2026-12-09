from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

LocatorKind = Literal["document", "table", "timeseries", "code", "binary"]
ParserTier = Literal["specialized", "generic", "fallback"]


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Locator(BaseModel):
    kind: LocatorKind
    page: int | None = None
    paragraph: int | None = None
    cell: str | None = None
    row: int | None = None
    column: str | None = None
    timestamp: str | None = None
    channel: str | None = None
    line: int | None = None


class TextUnit(BaseModel):
    unit_id: str
    text: str
    locator: Locator
    metadata: dict[str, Any] = Field(default_factory=dict)


class StructureNode(BaseModel):
    node_id: str
    kind: str
    title: str = ""
    unit_ids: list[str] = Field(default_factory=list)
    children: list[str] = Field(default_factory=list)


class AttachmentAsset(BaseModel):
    asset_id: str
    media_type: str
    content_hash: str
    size: int = Field(ge=0)


class ParseMetadata(BaseModel):
    parser_name: str
    parser_version: str
    duration_ms: int = Field(ge=0)
    warnings: list[str] = Field(default_factory=list)
    external_tool_version: str | None = None


class PageSize(BaseModel):
    width: float = Field(ge=0)
    height: float = Field(ge=0)


class ParsedArtifact(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text_units: list[TextUnit]
    structures: list[StructureNode]
    locator: Locator
    attachments: list[AttachmentAsset]
    parse_metadata: ParseMetadata
    encoding: str
    language: str
    page_size: PageSize
    unit: str


class ParseAttempt(BaseModel):
    parser_name: str
    parser_version: str
    tier: ParserTier
    succeeded: bool
    error: str | None = None
    location_hint: str | None = None
    attempted_at: datetime = Field(default_factory=utc_now)


class CorrectionDiff(BaseModel):
    target_path: str
    before_value: Any
    after_value: Any


class ParsedArtifactVersion(BaseModel):
    raw_data_id: str
    version: int = Field(ge=1)
    artifact: ParsedArtifact
    created_by: str
    reason: str = ""
    previous_version: int | None = None
    corrections: list[CorrectionDiff] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=utc_now)


class ParseResult(BaseModel):
    raw_data_id: str
    status: Literal["parsed", "unparsed"]
    artifact_version: ParsedArtifactVersion | None = None
    attempts: list[ParseAttempt] = Field(default_factory=list)
