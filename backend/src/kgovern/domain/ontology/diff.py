from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from kgovern.domain.models.ontology import (
    OntologyClass,
    OntologyConstraint,
    OntologyProperty,
    OntologyRelation,
    OntologySchema,
    SkosConcept,
)

BumpLevel = Literal["major", "minor", "patch"]
ChangeType = Literal["create", "update", "delete", "deprecate", "restore", "rename", "merge", "split"]
_BUMP_RANK: dict[BumpLevel, int] = {"patch": 0, "minor": 1, "major": 2}


class GroupDiff(BaseModel):
    added: list[str] = Field(default_factory=list)
    removed: list[str] = Field(default_factory=list)
    modified: list[str] = Field(default_factory=list)


class OntologyDiff(BaseModel):
    classes: GroupDiff = Field(default_factory=GroupDiff)
    properties: GroupDiff = Field(default_factory=GroupDiff)
    relations: GroupDiff = Field(default_factory=GroupDiff)
    constraints: GroupDiff = Field(default_factory=GroupDiff)
    concepts: GroupDiff = Field(default_factory=GroupDiff)
    recommended_bump: BumpLevel = "patch"
    change_types: list[ChangeType] = Field(default_factory=list)
    breaking_reasons: list[str] = Field(default_factory=list)


def bump_version(current: str, level: BumpLevel) -> str:
    major, minor, patch = (int(part) for part in current.split("."))
    if level == "major":
        return f"{major + 1}.0.0"
    if level == "minor":
        return f"{major}.{minor + 1}.0"
    return f"{major}.{minor}.{patch + 1}"


def _raise_bump(current: BumpLevel, candidate: BumpLevel) -> BumpLevel:
    return candidate if _BUMP_RANK[candidate] > _BUMP_RANK[current] else current


def _diff_group(before_items: list[Any], after_items: list[Any]) -> tuple[GroupDiff, dict[str, Any], dict[str, Any]]:
    before_map = {item.id: item for item in before_items}
    after_map = {item.id: item for item in after_items}
    added = sorted(after_map.keys() - before_map.keys())
    removed = sorted(before_map.keys() - after_map.keys())
    modified = sorted(
        item_id
        for item_id in (before_map.keys() & after_map.keys())
        if before_map[item_id].model_dump() != after_map[item_id].model_dump()
    )
    return GroupDiff(added=added, removed=removed, modified=modified), before_map, after_map


def _is_constraint_tightened(before: OntologyConstraint, after: OntologyConstraint) -> bool:
    if (before.target_class, before.target_property, before.kind) != (
        after.target_class,
        after.target_property,
        after.kind,
    ):
        return True
    if after.kind == "range":
        old_min = before.rule.get("min")
        new_min = after.rule.get("min")
        old_max = before.rule.get("max")
        new_max = after.rule.get("max")
        min_tightened = new_min is not None and (old_min is None or new_min > old_min)
        max_tightened = new_max is not None and (old_max is None or new_max < old_max)
        return min_tightened or max_tightened
    if after.kind == "enum":
        old_values = set(before.rule.get("values", []))
        new_values = set(after.rule.get("values", []))
        return not old_values.issubset(new_values)
    if after.kind == "required":
        return bool(after.rule.get("required", True)) and not bool(before.rule.get("required", False))
    return before.rule != after.rule


def diff_schemas(before: OntologySchema, after: OntologySchema) -> OntologyDiff:
    class_diff, before_classes, after_classes = _diff_group(before.classes, after.classes)
    prop_diff, before_props, after_props = _diff_group(before.properties, after.properties)
    rel_diff, before_rels, after_rels = _diff_group(before.relations, after.relations)
    con_diff, before_cons, after_cons = _diff_group(before.constraints, after.constraints)
    concept_diff, before_concepts, after_concepts = _diff_group(before.concepts, after.concepts)

    bump: BumpLevel = "patch"
    change_types: set[ChangeType] = set()
    breaking_reasons: list[str] = []

    if before.namespace != after.namespace:
        bump = _raise_bump(bump, "major")
        change_types.add("update")
        breaking_reasons.append("namespace_changed")
    if before.id_strategy != after.id_strategy:
        bump = _raise_bump(bump, "major")
        change_types.add("update")
        breaking_reasons.append("id_strategy_changed")

    for group_name, group in (
        ("class", class_diff),
        ("property", prop_diff),
        ("relation", rel_diff),
        ("concept", concept_diff),
    ):
        if group.added:
            bump = _raise_bump(bump, "minor")
            change_types.add("create")
        if group.removed:
            bump = _raise_bump(bump, "major")
            change_types.add("delete")
            for item_id in group.removed:
                breaking_reasons.append(f"{group_name}_removed:{item_id}")

    if con_diff.added:
        change_types.add("create")
        for cid in con_diff.added:
            bump = _raise_bump(bump, "major")
            breaking_reasons.append(f"constraint_added:{cid}")
    if con_diff.removed:
        change_types.add("delete")
        bump = _raise_bump(bump, "minor")

    for cid in class_diff.modified:
        old_cls: OntologyClass = before_classes[cid]
        new_cls: OntologyClass = after_classes[cid]
        if old_cls.deprecated != new_cls.deprecated:
            change_types.add("deprecate" if new_cls.deprecated else "restore")
            bump = _raise_bump(bump, "minor")
        elif old_cls.parent != new_cls.parent:
            change_types.add("update")
            bump = _raise_bump(bump, "major")
            breaking_reasons.append(f"class_parent_changed:{cid}")
        else:
            change_types.add("update")
            if old_cls.aliases != new_cls.aliases:
                bump = _raise_bump(bump, "minor")

    for pid in prop_diff.modified:
        old_prop: OntologyProperty = before_props[pid]
        new_prop: OntologyProperty = after_props[pid]
        if old_prop.deprecated != new_prop.deprecated:
            change_types.add("deprecate" if new_prop.deprecated else "restore")
            bump = _raise_bump(bump, "minor")
        elif old_prop.domain_class != new_prop.domain_class or old_prop.datatype != new_prop.datatype:
            change_types.add("update")
            bump = _raise_bump(bump, "major")
            breaking_reasons.append(f"property_signature_changed:{pid}")
        elif not old_prop.required and new_prop.required:
            change_types.add("update")
            bump = _raise_bump(bump, "major")
            breaking_reasons.append(f"property_tightened_required:{pid}")
        elif old_prop.required and not new_prop.required:
            change_types.add("update")
            bump = _raise_bump(bump, "minor")
        else:
            change_types.add("update")

    for rid in rel_diff.modified:
        old_rel: OntologyRelation = before_rels[rid]
        new_rel: OntologyRelation = after_rels[rid]
        if old_rel.deprecated != new_rel.deprecated:
            change_types.add("deprecate" if new_rel.deprecated else "restore")
            bump = _raise_bump(bump, "minor")
        elif (old_rel.source_class, old_rel.target_class) != (new_rel.source_class, new_rel.target_class):
            change_types.add("update")
            bump = _raise_bump(bump, "major")
            breaking_reasons.append(f"relation_endpoints_changed:{rid}")
        else:
            change_types.add("update")

    for cid in con_diff.modified:
        old_con: OntologyConstraint = before_cons[cid]
        new_con: OntologyConstraint = after_cons[cid]
        change_types.add("update")
        if _is_constraint_tightened(old_con, new_con):
            bump = _raise_bump(bump, "major")
            breaking_reasons.append(f"constraint_tightened:{cid}")
        elif old_con.rule != new_con.rule:
            bump = _raise_bump(bump, "minor")

    for concept_id in concept_diff.modified:
        old_concept: SkosConcept = before_concepts[concept_id]
        new_concept: SkosConcept = after_concepts[concept_id]
        if old_concept.deprecated != new_concept.deprecated:
            change_types.add("deprecate" if new_concept.deprecated else "restore")
            bump = _raise_bump(bump, "minor")
        else:
            change_types.add("update")
            if old_concept.scheme != new_concept.scheme or old_concept.broader != new_concept.broader:
                bump = _raise_bump(bump, "minor")

    if before.labels != after.labels or before.description != after.description:
        change_types.add("update")

    return OntologyDiff(
        classes=class_diff,
        properties=prop_diff,
        relations=rel_diff,
        constraints=con_diff,
        concepts=concept_diff,
        recommended_bump=bump,
        change_types=sorted(change_types),
        breaking_reasons=sorted(breaking_reasons),
    )
