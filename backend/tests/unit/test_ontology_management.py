from __future__ import annotations

import pytest
from rdflib import Graph
from rdflib.compare import isomorphic

from kgovern.application.ontology.management import (
    OntologyManagementService,
    OntologyNotFoundError,
    ProposalStateError,
)
from kgovern.domain.models.ontology import (
    OntologyClass,
    OntologyLayout,
    OntologyProperty,
    OntologyRelation,
    OntologySchema,
)
from kgovern.domain.ontology.codec import export_rdf
from kgovern.domain.ontology.impact import ExtractionTemplateRef, GraphFact
from kgovern.repositories.memory.ontology_repo import InMemoryOntologyRepository


def _initial_schema(ontology_id: str = "sample_domain") -> OntologySchema:
    return OntologySchema(
        ontology_id=ontology_id,
        namespace=f"urn:kgovern:schema:{ontology_id}:",
        labels={"zh-CN": "示例本体", "en-US": "Sample Ontology"},
        classes=[
            OntologyClass(id="Artifact", labels={"zh-CN": "制品", "en-US": "Artifact"}),
            OntologyClass(id="Run", labels={"zh-CN": "运行", "en-US": "Run"}),
        ],
        properties=[
            OntologyProperty(id="code", domain_class="Artifact", datatype="string", required=False),
        ],
        relations=[
            OntologyRelation(id="produced_by", source_class="Artifact", target_class="Run"),
        ],
    )


def test_crud_versioning_proposals_and_history_export() -> None:
    service = OntologyManagementService(InMemoryOntologyRepository())
    created = service.create_ontology(_initial_schema(), actor_id="author_1", summary="init")
    assert created.version == "1.0.0"
    assert service.list_ontologies()[0].ontology_id == "sample_domain"

    proposed_schema = created.schema_data.model_copy(deep=True)
    proposed_schema.classes.append(OntologyClass(id="Report", labels={"zh-CN": "报告", "en-US": "Report"}))
    proposal = service.submit_proposal(
        "sample_domain",
        proposed_schema,
        actor_id="author_1",
        reason="add report class",
    )
    assert proposal.status == "pending"
    assert proposal.diff.recommended_bump == "minor"
    assert service.get_version("sample_domain").version == "1.0.0"

    approved_version = service.approve_proposal(
        proposal.proposal_id,
        reviewer_id="reviewer_1",
        comment="looks good",
    )
    assert approved_version.version == "1.1.0"
    assert [item.version for item in service.list_versions("sample_domain")] == ["1.0.0", "1.1.0"]

    diff = service.compare_versions("sample_domain", "1.0.0", "1.1.0")
    assert diff.classes.added == ["Report"]
    assert diff.recommended_bump == "minor"

    v1_ttl = service.export_version("sample_domain", version="1.0.0", fmt="turtle")
    assert "Report" not in v1_ttl
    v2_ttl = service.export_version("sample_domain", version="1.1.0", fmt="turtle")
    assert "Report" in v2_ttl

    service.delete_ontology("sample_domain", actor_id="admin_1", reason="retire")
    assert service.list_ontologies() == []
    assert service.get_version("sample_domain", version="1.0.0", include_deleted=True).version == "1.0.0"
    with pytest.raises(OntologyNotFoundError):
        service.get_version("sample_domain")


def test_layout_persistence_never_creates_new_ontology_version() -> None:
    service = OntologyManagementService(InMemoryOntologyRepository())
    created = service.create_ontology(_initial_schema(), actor_id="author_1", summary="init")
    assert created.version == "1.0.0"

    saved = service.save_layout(
        "sample_domain",
        OntologyLayout(
            nodes={"Artifact": {"x": 140, "y": 210}, "Run": {"x": 420, "y": 210}},
            collapsed=["Run"],
            groups={"core": ["Artifact"]},
        ),
        actor_id="author_1",
    )
    assert saved.revision == 1
    reloaded = service.get_layout("sample_domain")
    assert reloaded.nodes["Artifact"] == {"x": 140, "y": 210}
    assert reloaded.collapsed == ["Run"]
    assert service.get_version("sample_domain").version == "1.0.0"
    assert len(service.list_versions("sample_domain")) == 1


def test_breaking_proposal_requires_migration_plan_and_import_turtle_roundtrip() -> None:
    service = OntologyManagementService(InMemoryOntologyRepository())
    schema = _initial_schema("imported_ont")
    ttl = export_rdf(schema, fmt="turtle")

    imported_ver = service.import_ontology("imported_ont", ttl, fmt="turtle", actor_id="author_1")
    exported_ttl = service.export_version("imported_ont", fmt="turtle")
    assert isomorphic(Graph().parse(data=ttl, format="turtle"), Graph().parse(data=exported_ttl, format="turtle"))
    assert imported_ver.version == "1.0.0"

    breaking_schema = imported_ver.schema_data.model_copy(deep=True)
    breaking_schema.properties[0].required = True
    proposal = service.submit_proposal(
        "imported_ont",
        breaking_schema,
        actor_id="author_1",
        reason="make code required",
        templates=[ExtractionTemplateRef(template_id="tpl_1", target_classes=["Artifact"], target_properties=["code"])],
        facts=[GraphFact(fact_id="f-1", entity_id="urn:kgovern:ent:Artifact:1", entity_class="Artifact", properties={})],
    )
    assert proposal.impact.breaking is True
    assert proposal.impact.affected_templates == ["tpl_1"]
    assert len(proposal.impact.non_compliant_facts) == 1

    with pytest.raises(ProposalStateError):
        service.approve_proposal(proposal.proposal_id, reviewer_id="rev_1", comment="no migration plan")

    approved = service.approve_proposal(
        proposal.proposal_id,
        reviewer_id="rev_1",
        comment="approved with migration",
        migration_plan="backfill Artifact.code before graph release",
    )
    assert approved.version == "2.0.0"
