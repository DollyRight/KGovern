from __future__ import annotations

from uuid import UUID

from kgovern.domain.models.ontology import (
    OntologyLayout,
    OntologyProposal,
    OntologyRecord,
    OntologyVersion,
)


class InMemoryOntologyRepository:
    def __init__(self) -> None:
        self._records: dict[str, OntologyRecord] = {}
        self._versions: dict[str, list[OntologyVersion]] = {}
        self._layouts: dict[str, OntologyLayout] = {}
        self._proposals: dict[UUID, OntologyProposal] = {}

    def save_record(self, record: OntologyRecord) -> OntologyRecord:
        self._records[record.ontology_id] = record
        return record

    def get_record(self, ontology_id: str, *, include_deleted: bool = False) -> OntologyRecord | None:
        record = self._records.get(ontology_id)
        if record is None or (record.deleted_at is not None and not include_deleted):
            return None
        return record

    def list_records(self, *, include_deleted: bool = False) -> list[OntologyRecord]:
        return [
            record
            for record in self._records.values()
            if include_deleted or record.deleted_at is None
        ]

    def add_version(self, version: OntologyVersion) -> OntologyVersion:
        self._versions.setdefault(version.ontology_id, []).append(version)
        return version

    def get_version(self, ontology_id: str, version: str) -> OntologyVersion | None:
        for item in self._versions.get(ontology_id, []):
            if item.version == version:
                return item
        return None

    def list_versions(self, ontology_id: str) -> list[OntologyVersion]:
        return list(self._versions.get(ontology_id, []))

    def save_layout(self, ontology_id: str, layout: OntologyLayout) -> OntologyLayout:
        self._layouts[ontology_id] = layout
        return layout

    def get_layout(self, ontology_id: str) -> OntologyLayout:
        return self._layouts.get(ontology_id, OntologyLayout())

    def save_proposal(self, proposal: OntologyProposal) -> OntologyProposal:
        self._proposals[proposal.proposal_id] = proposal
        return proposal

    def get_proposal(self, proposal_id: str | UUID) -> OntologyProposal | None:
        try:
            key = UUID(str(proposal_id))
        except ValueError:
            return None
        return self._proposals.get(key)

    def list_proposals(self, ontology_id: str | None = None) -> list[OntologyProposal]:
        items = list(self._proposals.values())
        if ontology_id is not None:
            items = [item for item in items if item.ontology_id == ontology_id]
        return items
