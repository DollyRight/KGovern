from __future__ import annotations

from uuid import UUID

from kgovern.domain.models.ontology import (
    OntologyLayout,
    OntologyProposal,
    OntologyRecord,
    OntologySchema,
    OntologyVersion,
    utc_now,
)
from kgovern.domain.ontology.codec import (
    RdfFormat,
    export_csv,
    export_png,
    export_rdf,
    export_svg,
    import_rdf,
)
from kgovern.domain.ontology.diff import OntologyDiff, bump_version, diff_schemas
from kgovern.domain.ontology.impact import (
    ExtractionTemplateRef,
    GraphFact,
    ImpactReport,
    analyze_impact,
)
from kgovern.domain.ports.ontology import OntologyRepository


class OntologyNotFoundError(LookupError):
    pass


class OntologyConflictError(ValueError):
    pass


class ProposalStateError(ValueError):
    pass


class OntologyManagementService:
    def __init__(self, repository: OntologyRepository) -> None:
        self.repository = repository
        self.layout_audit: list[dict[str, str | int]] = []

    def create_ontology(
        self,
        schema: OntologySchema,
        *,
        actor_id: str,
        summary: str = "",
    ) -> OntologyVersion:
        if self.repository.get_record(schema.ontology_id, include_deleted=True) is not None:
            raise OntologyConflictError(f"Ontology '{schema.ontology_id}' already exists")
        version = OntologyVersion(
            ontology_id=schema.ontology_id,
            version="1.0.0",
            schema_data=schema.model_copy(deep=True),
            summary=summary,
            author_id=actor_id,
            change_types=["create"],
        )
        self.repository.add_version(version)
        self.repository.save_record(OntologyRecord(ontology_id=schema.ontology_id, latest_version="1.0.0"))
        return version

    def list_ontologies(self, *, include_deleted: bool = False) -> list[OntologyRecord]:
        return self.repository.list_records(include_deleted=include_deleted)

    def get_version(
        self,
        ontology_id: str,
        *,
        version: str | None = None,
        include_deleted: bool = False,
    ) -> OntologyVersion:
        record = self.repository.get_record(ontology_id, include_deleted=include_deleted)
        if record is None:
            raise OntologyNotFoundError(ontology_id)
        target = version or record.latest_version
        found = self.repository.get_version(ontology_id, target)
        if found is None:
            raise OntologyNotFoundError(f"{ontology_id}@{target}")
        return found

    def list_versions(self, ontology_id: str, *, include_deleted: bool = False) -> list[OntologyVersion]:
        if self.repository.get_record(ontology_id, include_deleted=include_deleted) is None:
            raise OntologyNotFoundError(ontology_id)
        return self.repository.list_versions(ontology_id)

    def delete_ontology(self, ontology_id: str, *, actor_id: str, reason: str) -> OntologyRecord:
        record = self.repository.get_record(ontology_id)
        if record is None:
            raise OntologyNotFoundError(ontology_id)
        updated = record.model_copy(
            update={"deleted_at": utc_now(), "deleted_by": actor_id, "delete_reason": reason}
        )
        return self.repository.save_record(updated)

    def compare_versions(self, ontology_id: str, from_version: str, to_version: str) -> OntologyDiff:
        left = self.get_version(ontology_id, version=from_version, include_deleted=True)
        right = self.get_version(ontology_id, version=to_version, include_deleted=True)
        return diff_schemas(left.schema_data, right.schema_data)

    def analyze_change_impact(
        self,
        ontology_id: str,
        candidate_schema: OntologySchema,
        *,
        templates: list[ExtractionTemplateRef] | None = None,
        facts: list[GraphFact] | None = None,
    ) -> ImpactReport:
        current = self.get_version(ontology_id)
        return analyze_impact(current.schema_data, candidate_schema, templates=templates, facts=facts)

    def submit_proposal(
        self,
        ontology_id: str,
        proposed_schema: OntologySchema,
        *,
        actor_id: str,
        reason: str,
        templates: list[ExtractionTemplateRef] | None = None,
        facts: list[GraphFact] | None = None,
    ) -> OntologyProposal:
        current = self.get_version(ontology_id)
        if proposed_schema.ontology_id != ontology_id:
            raise ValueError("Proposed schema ontology_id mismatch")
        diff = diff_schemas(current.schema_data, proposed_schema)
        impact = analyze_impact(current.schema_data, proposed_schema, templates=templates, facts=facts)
        proposal = OntologyProposal(
            ontology_id=ontology_id,
            base_version=current.version,
            proposed_schema=proposed_schema.model_copy(deep=True),
            author_id=actor_id,
            reason=reason,
            status="pending",
            diff=diff,
            impact=impact,
        )
        return self.repository.save_proposal(proposal)

    def list_proposals(self, ontology_id: str | None = None) -> list[OntologyProposal]:
        return self.repository.list_proposals(ontology_id)

    def approve_proposal(
        self,
        proposal_id: str | UUID,
        *,
        reviewer_id: str,
        comment: str,
        migration_plan: str | None = None,
    ) -> OntologyVersion:
        proposal = self.repository.get_proposal(proposal_id)
        if proposal is None:
            raise OntologyNotFoundError(str(proposal_id))
        if proposal.status != "pending":
            raise ProposalStateError(f"Proposal '{proposal_id}' is not pending")
        if proposal.impact.requires_migration_plan and not (migration_plan and migration_plan.strip()):
            raise ProposalStateError("Breaking ontology change requires a migration plan")

        record = self.repository.get_record(proposal.ontology_id)
        if record is None:
            raise OntologyNotFoundError(proposal.ontology_id)

        next_version = bump_version(record.latest_version, proposal.diff.recommended_bump)
        new_version = OntologyVersion(
            ontology_id=proposal.ontology_id,
            version=next_version,
            schema_data=proposal.proposed_schema.model_copy(deep=True),
            summary=comment,
            reason=proposal.reason,
            author_id=proposal.author_id,
            reviewer_id=reviewer_id,
            based_on_version=record.latest_version,
            change_types=list(proposal.diff.change_types),
        )
        self.repository.add_version(new_version)
        self.repository.save_record(record.model_copy(update={"latest_version": next_version}))
        self.repository.save_proposal(
            proposal.model_copy(
                update={
                    "status": "approved",
                    "reviewer_id": reviewer_id,
                    "review_comment": comment,
                    "migration_plan": migration_plan,
                    "resulting_version": next_version,
                    "decided_at": utc_now(),
                }
            )
        )
        return new_version

    def reject_proposal(self, proposal_id: str | UUID, *, reviewer_id: str, comment: str) -> OntologyProposal:
        proposal = self.repository.get_proposal(proposal_id)
        if proposal is None:
            raise OntologyNotFoundError(str(proposal_id))
        if proposal.status != "pending":
            raise ProposalStateError(f"Proposal '{proposal_id}' is not pending")
        if not comment.strip():
            raise ProposalStateError("Rejection comment is required")
        updated = proposal.model_copy(
            update={
                "status": "rejected",
                "reviewer_id": reviewer_id,
                "review_comment": comment,
                "decided_at": utc_now(),
            }
        )
        return self.repository.save_proposal(updated)

    def save_layout(self, ontology_id: str, layout: OntologyLayout, *, actor_id: str) -> OntologyLayout:
        if self.repository.get_record(ontology_id) is None:
            raise OntologyNotFoundError(ontology_id)
        current = self.repository.get_layout(ontology_id)
        saved = layout.model_copy(
            update={
                "revision": current.revision + 1,
                "updated_by": actor_id,
                "updated_at": utc_now(),
            }
        )
        self.repository.save_layout(ontology_id, saved)
        self.layout_audit.append({"ontology_id": ontology_id, "actor_id": actor_id, "revision": saved.revision})
        return saved

    def get_layout(self, ontology_id: str) -> OntologyLayout:
        if self.repository.get_record(ontology_id, include_deleted=True) is None:
            raise OntologyNotFoundError(ontology_id)
        return self.repository.get_layout(ontology_id)

    def export_version(
        self,
        ontology_id: str,
        *,
        version: str | None = None,
        fmt: RdfFormat = "turtle",
    ) -> str:
        item = self.get_version(ontology_id, version=version, include_deleted=True)
        return export_rdf(item.schema_data, fmt=fmt)

    def export_svg(self, ontology_id: str, *, version: str | None = None) -> str:
        item = self.get_version(ontology_id, version=version, include_deleted=True)
        layout = self.repository.get_layout(ontology_id)
        return export_svg(item.schema_data, positions=layout.nodes)

    def export_png(self, ontology_id: str, *, version: str | None = None) -> bytes:
        item = self.get_version(ontology_id, version=version, include_deleted=True)
        layout = self.repository.get_layout(ontology_id)
        return export_png(item.schema_data, positions=layout.nodes)

    def export_csv(self, ontology_id: str, *, version: str | None = None) -> str:
        item = self.get_version(ontology_id, version=version, include_deleted=True)
        return export_csv(item.schema_data)

    def import_ontology(
        self,
        ontology_id: str,
        data: str,
        *,
        fmt: RdfFormat = "turtle",
        actor_id: str,
        summary: str = "imported",
    ) -> OntologyVersion:
        schema = import_rdf(data, ontology_id=ontology_id, fmt=fmt)
        return self.create_ontology(schema, actor_id=actor_id, summary=summary)
