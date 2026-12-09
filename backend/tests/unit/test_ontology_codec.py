from __future__ import annotations

from rdflib import Graph, Namespace
from rdflib.compare import isomorphic

from kgovern.domain.models.ontology import (
    OntologyClass,
    OntologyConstraint,
    OntologyProperty,
    OntologyRelation,
    OntologySchema,
    SkosConcept,
)
from kgovern.domain.ontology.codec import (
    export_csv,
    export_png,
    export_rdf,
    export_svg,
    import_rdf,
)


def _sample_schema() -> OntologySchema:
    return OntologySchema(
        ontology_id="sample_ont",
        namespace="urn:kgovern:schema:sample_ont:",
        labels={"zh-CN": "示例本体", "en-US": "Sample Ontology"},
        classes=[
            OntologyClass(id="Node", labels={"zh-CN": "节点", "en-US": "Node"}),
            OntologyClass(id="Record", parent="Node", labels={"zh-CN": "记录", "en-US": "Record"}),
        ],
        properties=[
            OntologyProperty(
                id="code",
                domain_class="Node",
                datatype="string",
                required=True,
                labels={"zh-CN": "编码", "en-US": "Code"},
            ),
            OntologyProperty(
                id="metric",
                domain_class="Record",
                datatype="number",
                required=False,
                labels={"zh-CN": "指标", "en-US": "Metric"},
            ),
        ],
        relations=[
            OntologyRelation(
                id="linked_to",
                source_class="Record",
                target_class="Node",
                labels={"zh-CN": "关联到", "en-US": "Linked To"},
            )
        ],
        constraints=[
            OntologyConstraint(
                id="metric_range",
                target_class="Record",
                target_property="metric",
                kind="range",
                rule={"min": 0, "max": 10},
            )
        ],
        concepts=[
            SkosConcept(id="top", scheme="cat", pref_label={"zh-CN": "顶层", "en-US": "Top"}),
            SkosConcept(id="mid", scheme="cat", broader=["top"], pref_label={"zh-CN": "中层", "en-US": "Mid"}),
            SkosConcept(id="leaf", scheme="cat", broader=["mid"], pref_label={"zh-CN": "底层", "en-US": "Leaf"}),
        ],
    )


def test_rdf_exports_parse_with_rdflib_and_roundtrip_isomorphic_turtle() -> None:
    schema = _sample_schema()

    turtle_text = export_rdf(schema, fmt="turtle")
    rdfxml_text = export_rdf(schema, fmt="xml")
    jsonld_text = export_rdf(schema, fmt="json-ld")

    g_ttl = Graph().parse(data=turtle_text, format="turtle")
    g_xml = Graph().parse(data=rdfxml_text, format="xml")
    g_jld = Graph().parse(data=jsonld_text, format="json-ld")

    assert len(g_ttl) > 0
    assert isomorphic(g_ttl, g_xml)
    assert isomorphic(g_ttl, g_jld)

    skos = Namespace("http://www.w3.org/2004/02/skos/core#")
    ns = Namespace(schema.namespace)
    assert (ns["leaf"], skos.broaderTransitive, ns["top"]) in g_ttl

    imported = import_rdf(turtle_text, ontology_id="sample_ont", fmt="turtle")
    reexported = export_rdf(imported, fmt="turtle")
    g_roundtrip = Graph().parse(data=reexported, format="turtle")
    assert isomorphic(g_ttl, g_roundtrip)


def test_ancillary_exports_produce_valid_svg_png_and_csv() -> None:
    schema = _sample_schema()
    layout = {"Node": {"x": 80, "y": 100}, "Record": {"x": 320, "y": 100}}

    svg = export_svg(schema, positions=layout)
    assert svg.startswith("<svg")
    assert "Node" in svg and "Record" in svg and "linked_to" in svg

    png_bytes = export_png(schema, positions=layout)
    assert png_bytes.startswith(b"\x89PNG\r\n\x1a\n")
    assert len(png_bytes) > 64

    csv_text = export_csv(schema)
    assert "kind,id,owner,detail" in csv_text
    assert "class,Node," in csv_text
    assert "property,code,Node," in csv_text
    assert "relation,linked_to,Record->Node" in csv_text
