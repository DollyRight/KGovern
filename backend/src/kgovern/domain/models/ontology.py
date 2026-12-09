from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, Field

PropertyDatatype = Literal["string", "number", "integer", "boolean", "date", "array", "object"]
ConstraintKind = Literal["required", "range", "pattern", "enum", "cardinality"]
IdStrategy = Literal["business_key", "ulid", "hybrid"]
ProposalStatus = Literal["draft", "pending", "approved", "rejected", "withdrawn"]


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class OntologyClass(BaseModel):
    id: str
    parent: str | None = None
    labels: dict[str, str] = Field(default_factory=dict)
    description: str = ""
    aliases: list[str] = Field(default_factory=list)
    deprecated: bool = False


class OntologyProperty(BaseModel):
    id: str
    domain_class: str
    datatype: PropertyDatatype = "string"
    required: bool = False
    labels: dict[str, str] = Field(default_factory=dict)
    description: str = ""
    deprecated: bool = False


class OntologyRelation(BaseModel):
    id: str
    source_class: str
    target_class: str
    labels: dict[str, str] = Field(default_factory=dict)
    description: str = ""
    deprecated: bool = False


class OntologyConstraint(BaseModel):
    id: str
    target_class: str
    target_property: str | None = None
    kind: ConstraintKind
    rule: dict[str, Any] = Field(default_factory=dict)
    description: str = ""


class SkosConcept(BaseModel):
    id: str
    scheme: str
    broader: list[str] = Field(default_factory=list)
    pref_label: dict[str, str] = Field(default_factory=dict)
    deprecated: bool = False


class OntologySchema(BaseModel):
    ontology_id: str
    namespace: str
    id_strategy: IdStrategy = "ulid"
    labels: dict[str, str] = Field(default_factory=dict)
    description: str = ""
    classes: list[OntologyClass] = Field(default_factory=list)
    properties: list[OntologyProperty] = Field(default_factory=list)
    relations: list[OntologyRelation] = Field(default_factory=list)
    constraints: list[OntologyConstraint] = Field(default_factory=list)
    concepts: list[SkosConcept] = Field(default_factory=list)


class OntologyVersion(BaseModel):
    ontology_id: str
    version: str
    schema_data: OntologySchema
    summary: str = ""
    reason: str = ""
    author_id: str
    reviewer_id: str | None = None
    based_on_version: str | None = None
    change_types: list[str] = Field(default_factory=list)
    deprecated: bool = False
    created_at: datetime = Field(default_factory=utc_now)


class OntologyLayout(BaseModel):
    nodes: dict[str, dict[str, float]] = Field(default_factory=dict)
    groups: dict[str, list[str]] = Field(default_factory=dict)
    collapsed: list[str] = Field(default_factory=list)
    revision: int = 0
    updated_by: str | None = None
    updated_at: datetime = Field(default_factory=utc_now)


class OntologyRecord(BaseModel):
    ontology_id: str
    latest_version: str
    deleted_at: datetime | None = None
    deleted_by: str | None = None
    delete_reason: str | None = None
    created_at: datetime = Field(default_factory=utc_now)


class OntologyProposal(BaseModel):
    proposal_id: UUID = Field(default_factory=uuid4)
    ontology_id: str
    base_version: str
    proposed_schema: OntologySchema
    author_id: str
    reason: str
    status: ProposalStatus = "pending"
    diff: Any
    impact: Any
    reviewer_id: str | None = None
    review_comment: str | None = None
    migration_plan: str | None = None
    resulting_version: str | None = None
    created_at: datetime = Field(default_factory=utc_now)
    decided_at: datetime | None = None
