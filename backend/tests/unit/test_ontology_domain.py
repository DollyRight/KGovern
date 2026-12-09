from __future__ import annotations

from kgovern.domain.models.ontology import (
    OntologyClass,
    OntologyConstraint,
    OntologyProperty,
    OntologyRelation,
    OntologySchema,
    SkosConcept,
)
from kgovern.domain.ontology.diff import diff_schemas
from kgovern.domain.ontology.impact import (
    ExtractionTemplateRef,
    GraphFact,
    analyze_impact,
)


def _base_schema() -> OntologySchema:
    return OntologySchema(
        ontology_id="demo_core",
        namespace="urn:kgovern:schema:demo_core:",
        classes=[
            OntologyClass(id="Artifact", labels={"zh-CN": "制品", "en-US": "Artifact"}),
            OntologyClass(id="Inspection", labels={"zh-CN": "检测", "en-US": "Inspection"}),
        ],
        properties=[
            OntologyProperty(
                id="code",
                domain_class="Artifact",
                datatype="string",
                required=False,
                labels={"zh-CN": "编码", "en-US": "Code"},
            ),
            OntologyProperty(
                id="score",
                domain_class="Inspection",
                datatype="number",
                required=True,
                labels={"zh-CN": "分值", "en-US": "Score"},
            ),
        ],
        relations=[
            OntologyRelation(
                id="verified_by",
                source_class="Artifact",
                target_class="Inspection",
                labels={"zh-CN": "由检测验证", "en-US": "Verified By"},
            ),
        ],
        constraints=[
            OntologyConstraint(
                id="score_range",
                target_class="Inspection",
                target_property="score",
                kind="range",
                rule={"min": 0, "max": 100},
            ),
            OntologyConstraint(
                id="code_pattern",
                target_class="Artifact",
                target_property="code",
                kind="pattern",
                rule={"regex": r"^[A-Z0-9-]+$"},
            ),
        ],
        concepts=[
            SkosConcept(id="root_cat", scheme="primary_taxonomy", pref_label={"zh-CN": "主分类", "en-US": "Root"}),
            SkosConcept(
                id="leaf_cat",
                scheme="primary_taxonomy",
                broader=["root_cat"],
                pref_label={"zh-CN": "子分类", "en-US": "Leaf"},
            ),
        ],
    )


def test_diff_lists_added_removed_modified_across_four_groups() -> None:
    before = _base_schema()
    after = _base_schema()
    after.classes = [
        OntologyClass(id="Artifact", labels={"zh-CN": "标准制品", "en-US": "Artifact"}),
        OntologyClass(id="Batch", labels={"zh-CN": "批次", "en-US": "Batch"}),
    ]
    after.properties = [
        OntologyProperty(
            id="code",
            domain_class="Artifact",
            datatype="string",
            required=True,
            labels={"zh-CN": "编码", "en-US": "Code"},
        ),
        OntologyProperty(
            id="batch_no",
            domain_class="Batch",
            datatype="string",
            required=False,
            labels={"zh-CN": "批号", "en-US": "Batch No"},
        ),
    ]
    after.relations = [
        OntologyRelation(
            id="verified_by",
            source_class="Artifact",
            target_class="Batch",
            labels={"zh-CN": "关联批次", "en-US": "Linked Batch"},
        ),
        OntologyRelation(
            id="belongs_to",
            source_class="Artifact",
            target_class="Batch",
            labels={"zh-CN": "归属", "en-US": "Belongs To"},
        ),
    ]
    after.constraints = [
        OntologyConstraint(
            id="code_pattern",
            target_class="Artifact",
            target_property="code",
            kind="pattern",
            rule={"regex": r"^ART-[0-9]+$"},
        ),
        OntologyConstraint(
            id="batch_required",
            target_class="Batch",
            target_property="batch_no",
            kind="required",
            rule={"required": True},
        ),
    ]

    result = diff_schemas(before, after)

    assert result.classes.added == ["Batch"]
    assert result.classes.removed == ["Inspection"]
    assert result.classes.modified == ["Artifact"]

    assert result.properties.added == ["batch_no"]
    assert result.properties.removed == ["score"]
    assert result.properties.modified == ["code"]

    assert result.relations.added == ["belongs_to"]
    assert result.relations.removed == []
    assert result.relations.modified == ["verified_by"]

    assert result.constraints.added == ["batch_required"]
    assert result.constraints.removed == ["score_range"]
    assert result.constraints.modified == ["code_pattern"]

    assert result.recommended_bump == "major"
    assert "delete" in result.change_types
    assert "create" in result.change_types
    assert "update" in result.change_types


def test_diff_classifies_minor_and_patch_bumps_by_compatibility() -> None:
    before = _base_schema()

    patch_after = _base_schema()
    patch_after.classes[0].labels["zh-CN"] = "制品节点"
    patch_diff = diff_schemas(before, patch_after)
    assert patch_diff.recommended_bump == "patch"

    minor_after = _base_schema()
    minor_after.classes.append(OntologyClass(id="Lot", labels={"zh-CN": "分组", "en-US": "Lot"}))
    minor_after.properties[1].required = False
    minor_diff = diff_schemas(before, minor_after)
    assert minor_diff.recommended_bump == "minor"

    major_after = _base_schema()
    major_after.properties[0].required = True
    major_diff = diff_schemas(before, major_after)
    assert major_diff.recommended_bump == "major"


def test_impact_analysis_identifies_elements_templates_and_non_compliant_facts() -> None:
    before = _base_schema()
    after = _base_schema()
    after.properties[0].required = True
    after.constraints[0].rule = {"min": 60, "max": 100}
    after.constraints[1].rule = {"regex": r"^ART-[0-9]+$"}

    templates = [
        ExtractionTemplateRef(
            template_id="tpl_artifact",
            target_classes=["Artifact"],
            target_properties=["code"],
        ),
        ExtractionTemplateRef(
            template_id="tpl_unrelated",
            target_classes=["Other"],
            target_properties=["note"],
        ),
    ]
    facts = [
        GraphFact(
            fact_id="f-1",
            entity_id="urn:kgovern:ent:Artifact:001",
            entity_class="Artifact",
            properties={"code": "LEGACY-1"},
        ),
        GraphFact(
            fact_id="f-2",
            entity_id="urn:kgovern:ent:Artifact:002",
            entity_class="Artifact",
            properties={},
        ),
        GraphFact(
            fact_id="f-3",
            entity_id="urn:kgovern:ent:Inspection:001",
            entity_class="Inspection",
            properties={"score": 45},
        ),
        GraphFact(
            fact_id="f-4",
            entity_id="urn:kgovern:ent:Inspection:002",
            entity_class="Inspection",
            properties={"score": 88},
        ),
    ]

    report = analyze_impact(before, after, templates=templates, facts=facts)

    assert report.breaking is True
    assert report.requires_migration_plan is True
    assert report.blocks_graph_release is True
    assert "code" in report.affected_properties
    assert {"score_range", "code_pattern"} <= set(report.affected_constraints)
    assert report.affected_templates == ["tpl_artifact"]
    violating_ids = {item.fact_id for item in report.non_compliant_facts}
    assert violating_ids == {"f-1", "f-2", "f-3"}
