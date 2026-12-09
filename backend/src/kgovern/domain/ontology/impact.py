from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel, Field

from kgovern.domain.models.ontology import OntologyConstraint, OntologyProperty, OntologySchema
from kgovern.domain.ontology.diff import diff_schemas


class ExtractionTemplateRef(BaseModel):
    template_id: str
    target_classes: list[str] = Field(default_factory=list)
    target_properties: list[str] = Field(default_factory=list)
    target_relations: list[str] = Field(default_factory=list)


class GraphFact(BaseModel):
    fact_id: str
    entity_id: str
    entity_class: str
    properties: dict[str, Any] = Field(default_factory=dict)
    relations: list[tuple[str, str]] = Field(default_factory=list)


class NonCompliantFact(BaseModel):
    fact_id: str
    entity_id: str
    entity_class: str
    reasons: list[str]


class ImpactReport(BaseModel):
    breaking: bool
    requires_migration_plan: bool
    blocks_ontology_publish: bool
    blocks_graph_release: bool
    affected_classes: list[str] = Field(default_factory=list)
    affected_properties: list[str] = Field(default_factory=list)
    affected_relations: list[str] = Field(default_factory=list)
    affected_constraints: list[str] = Field(default_factory=list)
    affected_templates: list[str] = Field(default_factory=list)
    non_compliant_facts: list[NonCompliantFact] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


def _matches_datatype(value: Any, datatype: str) -> bool:
    if datatype == "string":
        return isinstance(value, str)
    if datatype == "integer":
        return type(value) is int
    if datatype == "number":
        return type(value) in (int, float)
    if datatype == "boolean":
        return type(value) is bool
    if datatype == "array":
        return isinstance(value, list)
    if datatype == "object":
        return isinstance(value, dict)
    if datatype == "date":
        return isinstance(value, str) and bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}", value))
    return True


def _check_constraint(constraint: OntologyConstraint, properties: dict[str, Any]) -> str | None:
    prop_name = constraint.target_property
    if prop_name is None:
        return None
    value = properties.get(prop_name)
    if constraint.kind == "required":
        if constraint.rule.get("required", True) and (value is None or value == ""):
            return f"constraint:{constraint.id}:missing_required:{prop_name}"
        return None
    if value is None:
        return None
    if constraint.kind == "range":
        if type(value) not in (int, float):
            return f"constraint:{constraint.id}:non_numeric:{prop_name}"
        min_val = constraint.rule.get("min")
        max_val = constraint.rule.get("max")
        if (min_val is not None and value < min_val) or (max_val is not None and value > max_val):
            return f"constraint:{constraint.id}:out_of_range:{prop_name}"
    elif constraint.kind == "pattern":
        regex = constraint.rule.get("regex", "")
        if not isinstance(value, str) or re.fullmatch(regex, value) is None:
            return f"constraint:{constraint.id}:pattern_mismatch:{prop_name}"
    elif constraint.kind == "enum":
        allowed = constraint.rule.get("values", [])
        if value not in allowed:
            return f"constraint:{constraint.id}:invalid_enum:{prop_name}"
    return None


def analyze_impact(
    before: OntologySchema,
    after: OntologySchema,
    *,
    templates: list[ExtractionTemplateRef] | None = None,
    facts: list[GraphFact] | None = None,
) -> ImpactReport:
    diff = diff_schemas(before, after)
    affected_classes = sorted(set(diff.classes.added + diff.classes.removed + diff.classes.modified))
    affected_properties = sorted(set(diff.properties.added + diff.properties.removed + diff.properties.modified))
    affected_relations = sorted(set(diff.relations.added + diff.relations.removed + diff.relations.modified))
    affected_constraints = sorted(set(diff.constraints.added + diff.constraints.removed + diff.constraints.modified))

    prop_classes = {
        prop.domain_class
        for prop in [*before.properties, *after.properties]
        if prop.id in affected_properties
    }
    con_classes = {
        con.target_class
        for con in [*before.constraints, *after.constraints]
        if con.id in affected_constraints
    }
    impacted_class_set = set(affected_classes) | prop_classes | con_classes
    impacted_prop_set = set(affected_properties) | {
        con.target_property
        for con in [*before.constraints, *after.constraints]
        if con.id in affected_constraints and con.target_property
    }
    impacted_rel_set = set(affected_relations)

    affected_templates: list[str] = []
    for template in templates or []:
        if (
            impacted_class_set.intersection(template.target_classes)
            or impacted_prop_set.intersection(template.target_properties)
            or impacted_rel_set.intersection(template.target_relations)
        ):
            affected_templates.append(template.template_id)

    class_ids = {cls.id for cls in after.classes}
    props_by_class: dict[str, list[OntologyProperty]] = {}
    for prop in after.properties:
        props_by_class.setdefault(prop.domain_class, []).append(prop)
    cons_by_class: dict[str, list[OntologyConstraint]] = {}
    for con in after.constraints:
        cons_by_class.setdefault(con.target_class, []).append(con)
    rel_map = {rel.id: rel for rel in after.relations}

    non_compliant: list[NonCompliantFact] = []
    for fact in facts or []:
        reasons: list[str] = []
        if fact.entity_class not in class_ids:
            reasons.append(f"class_removed:{fact.entity_class}")
        else:
            for prop in props_by_class.get(fact.entity_class, []):
                if prop.id not in fact.properties or fact.properties[prop.id] is None or fact.properties[prop.id] == "":
                    if prop.required:
                        reasons.append(f"missing_required_property:{prop.id}")
                elif not _matches_datatype(fact.properties[prop.id], prop.datatype):
                    reasons.append(f"datatype_mismatch:{prop.id}")
            for con in cons_by_class.get(fact.entity_class, []):
                violation = _check_constraint(con, fact.properties)
                if violation:
                    reasons.append(violation)
            for rel_id, target_class in fact.relations:
                rel_def = rel_map.get(rel_id)
                if rel_def is None:
                    reasons.append(f"relation_removed:{rel_id}")
                elif rel_def.source_class != fact.entity_class or rel_def.target_class != target_class:
                    reasons.append(f"relation_mismatch:{rel_id}")
        if reasons:
            non_compliant.append(
                NonCompliantFact(
                    fact_id=fact.fact_id,
                    entity_id=fact.entity_id,
                    entity_class=fact.entity_class,
                    reasons=sorted(reasons),
                )
            )

    breaking = diff.recommended_bump == "major"
    warnings = []
    if not breaking and (affected_classes or affected_properties or affected_relations):
        warnings.append("additive_or_compatible_change")

    return ImpactReport(
        breaking=breaking,
        requires_migration_plan=breaking,
        blocks_ontology_publish=breaking,
        blocks_graph_release=bool(non_compliant),
        affected_classes=sorted(impacted_class_set),
        affected_properties=sorted(impacted_prop_set),
        affected_relations=affected_relations,
        affected_constraints=affected_constraints,
        affected_templates=sorted(affected_templates),
        non_compliant_facts=non_compliant,
        warnings=warnings,
    )
