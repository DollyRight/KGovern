from __future__ import annotations

import csv
import html
import io
import json
import struct
import zlib
from typing import Any, Literal

from rdflib import Graph, Literal as RdfLiteral, Namespace, RDF, RDFS, URIRef, XSD
from rdflib.namespace import OWL, SKOS

from kgovern.domain.models.ontology import (
    OntologyClass,
    OntologyConstraint,
    OntologyProperty,
    OntologyRelation,
    OntologySchema,
    PropertyDatatype,
    SkosConcept,
)

RdfFormat = Literal["turtle", "xml", "json-ld"]
KG_META = Namespace("urn:kgovern:meta:")

_XSD_BY_DATATYPE: dict[PropertyDatatype, URIRef] = {
    "string": XSD.string,
    "number": XSD.double,
    "integer": XSD.integer,
    "boolean": XSD.boolean,
    "date": XSD.date,
    "array": KG_META["array"],
    "object": KG_META["object"],
}
_DATATYPE_BY_XSD: dict[URIRef, PropertyDatatype] = {uri: name for name, uri in _XSD_BY_DATATYPE.items()}


def _local_name(uri: URIRef, namespace: str) -> str:
    text = str(uri)
    if text.startswith(namespace):
        return text[len(namespace) :]
    for sep in ("#", "/", ":"):
        if sep in text:
            return text.rsplit(sep, 1)[-1]
    return text


def _add_labels(graph: Graph, subject: URIRef, predicate: URIRef, labels: dict[str, str]) -> None:
    for lang, text in sorted(labels.items()):
        graph.add((subject, predicate, RdfLiteral(text, lang=lang)))


def _read_labels(graph: Graph, subject: URIRef, predicate: URIRef) -> dict[str, str]:
    labels: dict[str, str] = {}
    for obj in graph.objects(subject, predicate):
        if isinstance(obj, RdfLiteral):
            lang = obj.language or "en-US"
            labels[lang] = str(obj)
    return labels


def _compute_broader_transitive(concepts: list[SkosConcept]) -> dict[str, set[str]]:
    direct = {concept.id: set(concept.broader) for concept in concepts}
    closure: dict[str, set[str]] = {}
    for concept_id in direct:
        visited: set[str] = set()
        stack = list(direct[concept_id])
        while stack:
            ancestor = stack.pop()
            if ancestor not in visited:
                visited.add(ancestor)
                stack.extend(direct.get(ancestor, set()))
        closure[concept_id] = visited
    return closure


def schema_to_graph(schema: OntologySchema) -> Graph:
    graph = Graph()
    ns = Namespace(schema.namespace)
    graph.bind("ont", ns)
    graph.bind("kgm", KG_META)
    graph.bind("owl", OWL)
    graph.bind("rdfs", RDFS)
    graph.bind("skos", SKOS)

    ont_uri = URIRef(schema.namespace)
    graph.add((ont_uri, RDF.type, OWL.Ontology))
    graph.add((ont_uri, KG_META["idStrategy"], RdfLiteral(schema.id_strategy)))
    _add_labels(graph, ont_uri, RDFS.label, schema.labels)
    if schema.description:
        graph.add((ont_uri, RDFS.comment, RdfLiteral(schema.description)))

    for cls_def in schema.classes:
        cls_uri = ns[cls_def.id]
        graph.add((cls_uri, RDF.type, OWL.Class))
        if cls_def.parent:
            graph.add((cls_uri, RDFS.subClassOf, ns[cls_def.parent]))
        _add_labels(graph, cls_uri, RDFS.label, cls_def.labels)
        if cls_def.description:
            graph.add((cls_uri, RDFS.comment, RdfLiteral(cls_def.description)))
        for alias in cls_def.aliases:
            graph.add((cls_uri, SKOS.altLabel, RdfLiteral(alias)))
        if cls_def.deprecated:
            graph.add((cls_uri, OWL.deprecated, RdfLiteral(True)))

    for prop in schema.properties:
        prop_uri = ns[prop.id]
        graph.add((prop_uri, RDF.type, OWL.DatatypeProperty))
        graph.add((prop_uri, RDFS.domain, ns[prop.domain_class]))
        graph.add((prop_uri, RDFS.range, _XSD_BY_DATATYPE[prop.datatype]))
        graph.add((prop_uri, KG_META["required"], RdfLiteral(prop.required)))
        _add_labels(graph, prop_uri, RDFS.label, prop.labels)
        if prop.description:
            graph.add((prop_uri, RDFS.comment, RdfLiteral(prop.description)))
        if prop.deprecated:
            graph.add((prop_uri, OWL.deprecated, RdfLiteral(True)))

    for rel in schema.relations:
        rel_uri = ns[rel.id]
        graph.add((rel_uri, RDF.type, OWL.ObjectProperty))
        graph.add((rel_uri, RDFS.domain, ns[rel.source_class]))
        graph.add((rel_uri, RDFS.range, ns[rel.target_class]))
        _add_labels(graph, rel_uri, RDFS.label, rel.labels)
        if rel.description:
            graph.add((rel_uri, RDFS.comment, RdfLiteral(rel.description)))
        if rel.deprecated:
            graph.add((rel_uri, OWL.deprecated, RdfLiteral(True)))

    for con in schema.constraints:
        con_uri = ns[f"constraint_{con.id}"]
        graph.add((con_uri, RDF.type, KG_META["Constraint"]))
        graph.add((con_uri, KG_META["constraintId"], RdfLiteral(con.id)))
        graph.add((con_uri, KG_META["targetClass"], ns[con.target_class]))
        if con.target_property:
            graph.add((con_uri, KG_META["targetProperty"], ns[con.target_property]))
        graph.add((con_uri, KG_META["kind"], RdfLiteral(con.kind)))
        graph.add((con_uri, KG_META["ruleJson"], RdfLiteral(json.dumps(con.rule, sort_keys=True))))
        if con.description:
            graph.add((con_uri, RDFS.comment, RdfLiteral(con.description)))

    closure = _compute_broader_transitive(schema.concepts)
    for concept in schema.concepts:
        concept_uri = ns[concept.id]
        scheme_uri = ns[f"scheme_{concept.scheme}"]
        graph.add((scheme_uri, RDF.type, SKOS.ConceptScheme))
        graph.add((scheme_uri, KG_META["schemeId"], RdfLiteral(concept.scheme)))
        graph.add((concept_uri, RDF.type, SKOS.Concept))
        graph.add((concept_uri, SKOS.inScheme, scheme_uri))
        for parent_id in concept.broader:
            graph.add((concept_uri, SKOS.broader, ns[parent_id]))
        for ancestor_id in sorted(closure.get(concept.id, set())):
            graph.add((concept_uri, SKOS.broaderTransitive, ns[ancestor_id]))
        _add_labels(graph, concept_uri, SKOS.prefLabel, concept.pref_label)
        if concept.deprecated:
            graph.add((concept_uri, OWL.deprecated, RdfLiteral(True)))

    return graph


def export_rdf(schema: OntologySchema, fmt: RdfFormat = "turtle") -> str:
    graph = schema_to_graph(schema)
    serialized = graph.serialize(format=fmt)
    return serialized.decode("utf-8") if isinstance(serialized, bytes) else serialized


def import_rdf(data: str, *, ontology_id: str, fmt: RdfFormat = "turtle") -> OntologySchema:
    graph = Graph()
    graph.parse(data=data, format=fmt)

    ont_uri = next(graph.subjects(RDF.type, OWL.Ontology), None)
    namespace = str(ont_uri) if ont_uri is not None else f"urn:kgovern:schema:{ontology_id}:"
    if not namespace.endswith((":", "#", "/")):
        namespace = f"{namespace}:"

    id_strategy_lit = graph.value(ont_uri, KG_META["idStrategy"]) if ont_uri else None
    id_strategy = str(id_strategy_lit) if id_strategy_lit else "ulid"
    labels = _read_labels(graph, ont_uri, RDFS.label) if ont_uri else {}
    desc_lit = graph.value(ont_uri, RDFS.comment) if ont_uri else None
    description = str(desc_lit) if desc_lit else ""

    classes: list[OntologyClass] = []
    for cls_uri in sorted(graph.subjects(RDF.type, OWL.Class), key=str):
        if not isinstance(cls_uri, URIRef):
            continue
        parent_uri = next(
            (obj for obj in graph.objects(cls_uri, RDFS.subClassOf) if isinstance(obj, URIRef)),
            None,
        )
        cls_desc = graph.value(cls_uri, RDFS.comment)
        aliases = sorted(str(obj) for obj in graph.objects(cls_uri, SKOS.altLabel))
        deprecated = bool(graph.value(cls_uri, OWL.deprecated))
        classes.append(
            OntologyClass(
                id=_local_name(cls_uri, namespace),
                parent=_local_name(parent_uri, namespace) if parent_uri else None,
                labels=_read_labels(graph, cls_uri, RDFS.label),
                description=str(cls_desc) if cls_desc else "",
                aliases=aliases,
                deprecated=deprecated,
            )
        )

    properties: list[OntologyProperty] = []
    for prop_uri in sorted(graph.subjects(RDF.type, OWL.DatatypeProperty), key=str):
        if not isinstance(prop_uri, URIRef):
            continue
        domain_uri = graph.value(prop_uri, RDFS.domain)
        range_uri = graph.value(prop_uri, RDFS.range)
        req_lit = graph.value(prop_uri, KG_META["required"])
        prop_desc = graph.value(prop_uri, RDFS.comment)
        datatype: PropertyDatatype = (
            _DATATYPE_BY_XSD.get(range_uri, "string") if isinstance(range_uri, URIRef) else "string"
        )
        properties.append(
            OntologyProperty(
                id=_local_name(prop_uri, namespace),
                domain_class=_local_name(domain_uri, namespace) if isinstance(domain_uri, URIRef) else "",
                datatype=datatype,
                required=(str(req_lit).lower() == "true") if req_lit is not None else False,
                labels=_read_labels(graph, prop_uri, RDFS.label),
                description=str(prop_desc) if prop_desc else "",
                deprecated=bool(graph.value(prop_uri, OWL.deprecated)),
            )
        )

    relations: list[OntologyRelation] = []
    for rel_uri in sorted(graph.subjects(RDF.type, OWL.ObjectProperty), key=str):
        if not isinstance(rel_uri, URIRef):
            continue
        domain_uri = graph.value(rel_uri, RDFS.domain)
        range_uri = graph.value(rel_uri, RDFS.range)
        rel_desc = graph.value(rel_uri, RDFS.comment)
        relations.append(
            OntologyRelation(
                id=_local_name(rel_uri, namespace),
                source_class=_local_name(domain_uri, namespace) if isinstance(domain_uri, URIRef) else "",
                target_class=_local_name(range_uri, namespace) if isinstance(range_uri, URIRef) else "",
                labels=_read_labels(graph, rel_uri, RDFS.label),
                description=str(rel_desc) if rel_desc else "",
                deprecated=bool(graph.value(rel_uri, OWL.deprecated)),
            )
        )

    constraints: list[OntologyConstraint] = []
    for con_uri in sorted(graph.subjects(RDF.type, KG_META["Constraint"]), key=str):
        if not isinstance(con_uri, URIRef):
            continue
        con_id_lit = graph.value(con_uri, KG_META["constraintId"])
        target_cls = graph.value(con_uri, KG_META["targetClass"])
        target_prop = graph.value(con_uri, KG_META["targetProperty"])
        kind_lit = graph.value(con_uri, KG_META["kind"])
        rule_lit = graph.value(con_uri, KG_META["ruleJson"])
        con_desc = graph.value(con_uri, RDFS.comment)
        constraints.append(
            OntologyConstraint(
                id=str(con_id_lit) if con_id_lit else _local_name(con_uri, namespace),
                target_class=_local_name(target_cls, namespace) if isinstance(target_cls, URIRef) else "",
                target_property=_local_name(target_prop, namespace) if isinstance(target_prop, URIRef) else None,
                kind=str(kind_lit) if kind_lit else "required",  # type: ignore[arg-type]
                rule=json.loads(str(rule_lit)) if rule_lit else {},
                description=str(con_desc) if con_desc else "",
            )
        )

    concepts: list[SkosConcept] = []
    for concept_uri in sorted(graph.subjects(RDF.type, SKOS.Concept), key=str):
        if not isinstance(concept_uri, URIRef):
            continue
        scheme_uri = graph.value(concept_uri, SKOS.inScheme)
        scheme_id_lit = graph.value(scheme_uri, KG_META["schemeId"]) if isinstance(scheme_uri, URIRef) else None
        scheme_name = (
            str(scheme_id_lit)
            if scheme_id_lit
            else (_local_name(scheme_uri, namespace) if isinstance(scheme_uri, URIRef) else "default")
        )
        broader = sorted(
            _local_name(obj, namespace) for obj in graph.objects(concept_uri, SKOS.broader) if isinstance(obj, URIRef)
        )
        concepts.append(
            SkosConcept(
                id=_local_name(concept_uri, namespace),
                scheme=scheme_name,
                broader=broader,
                pref_label=_read_labels(graph, concept_uri, SKOS.prefLabel),
                deprecated=bool(graph.value(concept_uri, OWL.deprecated)),
            )
        )

    return OntologySchema(
        ontology_id=ontology_id,
        namespace=namespace,
        id_strategy=id_strategy,  # type: ignore[arg-type]
        labels=labels,
        description=description,
        classes=classes,
        properties=properties,
        relations=relations,
        constraints=constraints,
        concepts=concepts,
    )


def _resolve_positions(schema: OntologySchema, positions: dict[str, dict[str, float]] | None) -> dict[str, tuple[float, float]]:
    coords: dict[str, tuple[float, float]] = {}
    for index, cls_def in enumerate(schema.classes):
        if positions and cls_def.id in positions:
            entry = positions[cls_def.id]
            coords[cls_def.id] = (float(entry.get("x", 0)), float(entry.get("y", 0)))
        else:
            coords[cls_def.id] = (80.0 + (index % 4) * 220.0, 80.0 + (index // 4) * 140.0)
    return coords


def export_svg(schema: OntologySchema, positions: dict[str, dict[str, float]] | None = None) -> str:
    coords = _resolve_positions(schema, positions)
    width = int(max((pos[0] for pos in coords.values()), default=400.0) + 260)
    height = int(max((pos[1] for pos in coords.values()), default=240.0) + 180)
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="#ffffff"/>',
    ]
    for rel in schema.relations:
        if rel.source_class in coords and rel.target_class in coords:
            sx, sy = coords[rel.source_class]
            tx, ty = coords[rel.target_class]
            mx, my = (sx + tx) / 2 + 70, (sy + ty) / 2 + 24
            parts.append(
                f'<line x1="{sx + 70}" y1="{sy + 24}" x2="{tx + 70}" y2="{ty + 24}" stroke="#64748b" stroke-width="1.5"/>'
            )
            parts.append(
                f'<text x="{mx}" y="{my - 6}" font-size="11" fill="#334155" text-anchor="middle">{html.escape(rel.id)}</text>'
            )
    for cls_def in schema.classes:
        x, y = coords[cls_def.id]
        parts.append(
            f'<rect x="{x}" y="{y}" width="140" height="48" rx="8" fill="#eff6ff" stroke="#2563eb" stroke-width="1.5"/>'
        )
        parts.append(
            f'<text x="{x + 70}" y="{y + 29}" font-size="13" fill="#0f172a" text-anchor="middle">{html.escape(cls_def.id)}</text>'
        )
    parts.append("</svg>")
    return "\n".join(parts)


def _png_chunk(tag: bytes, payload: bytes) -> bytes:
    return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", zlib.crc32(tag + payload) & 0xFFFFFFFF)


def export_png(schema: OntologySchema, positions: dict[str, dict[str, float]] | None = None) -> bytes:
    coords = _resolve_positions(schema, positions)
    width = max(160, min(800, int(max((pos[0] for pos in coords.values()), default=200.0) + 180)))
    height = max(120, min(600, int(max((pos[1] for pos in coords.values()), default=120.0) + 120)))
    canvas = bytearray([255] * (width * height * 3))

    def fill_rect(x0: int, y0: int, rect_w: int, rect_h: int, color: tuple[int, int, int]) -> None:
        for py in range(max(0, y0), min(height, y0 + rect_h)):
            row_offset = py * width * 3
            for px in range(max(0, x0), min(width, x0 + rect_w)):
                idx = row_offset + px * 3
                canvas[idx : idx + 3] = bytes(color)

    for cls_def in schema.classes:
        cx, cy = (int(coords[cls_def.id][0]), int(coords[cls_def.id][1]))
        fill_rect(cx, cy, 120, 40, (37, 99, 235))
        fill_rect(cx + 2, cy + 2, 116, 36, (239, 246, 255))

    raw_rows = bytearray()
    stride = width * 3
    for row_index in range(height):
        raw_rows.append(0)
        start = row_index * stride
        raw_rows.extend(canvas[start : start + stride])

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", zlib.compress(bytes(raw_rows)))
        + _png_chunk(b"IEND", b"")
    )


def export_csv(schema: OntologySchema) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(["kind", "id", "owner", "detail"])
    for cls_def in schema.classes:
        writer.writerow(["class", cls_def.id, cls_def.parent or "", cls_def.description])
    for prop in schema.properties:
        writer.writerow(["property", prop.id, prop.domain_class, f"{prop.datatype};required={prop.required}"])
    for rel in schema.relations:
        writer.writerow(["relation", rel.id, f"{rel.source_class}->{rel.target_class}", rel.description])
    for con in schema.constraints:
        writer.writerow(["constraint", con.id, con.target_class, f"{con.kind}:{json.dumps(con.rule, sort_keys=True)}"])
    for concept in schema.concepts:
        writer.writerow(["concept", concept.id, concept.scheme, ",".join(concept.broader)])
    return buffer.getvalue()
