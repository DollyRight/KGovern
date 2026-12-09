from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
from rdflib import Graph
from rdflib.compare import isomorphic

from kgovern.interfaces.web.app import create_app


def _schema_payload(ontology_id: str = "api_ont") -> dict:
    return {
        "ontology_id": ontology_id,
        "namespace": f"urn:kgovern:schema:{ontology_id}:",
        "labels": {"zh-CN": "接口本体", "en-US": "API Ontology"},
        "classes": [
            {"id": "Artifact", "labels": {"zh-CN": "制品", "en-US": "Artifact"}},
            {"id": "Check", "labels": {"zh-CN": "检验", "en-US": "Check"}},
        ],
        "properties": [
            {"id": "code", "domain_class": "Artifact", "datatype": "string", "required": False},
        ],
        "relations": [
            {"id": "checked_by", "source_class": "Artifact", "target_class": "Check"},
        ],
        "constraints": [],
        "concepts": [],
    }


def test_ontology_api_end_to_end_lifecycle(tmp_path: Path) -> None:
    repo_root = Path(__file__).resolve().parents[3]
    client = TestClient(create_app(root=repo_root, blob_root=tmp_path / "blobs"))

    created = client.post(
        "/api/ontologies",
        json={"schema_data": _schema_payload(), "actor_id": "author_1", "summary": "v1"},
    )
    assert created.status_code == 201
    assert created.json()["version"] == "1.0.0"

    saved_layout = client.put(
        "/api/ontologies/api_ont/layout",
        json={
            "layout": {"nodes": {"Artifact": {"x": 120, "y": 90}, "Check": {"x": 360, "y": 90}}},
            "actor_id": "author_1",
        },
    )
    assert saved_layout.status_code == 200
    assert saved_layout.json()["revision"] == 1
    assert client.get("/api/ontologies/api_ont").json()["version"] == "1.0.0"

    next_schema = _schema_payload()
    next_schema["classes"].append({"id": "Tag", "labels": {"zh-CN": "标记", "en-US": "Tag"}})
    proposal = client.post(
        "/api/ontologies/api_ont/proposals",
        json={"proposed_schema": next_schema, "actor_id": "author_1", "reason": "add tag"},
    )
    assert proposal.status_code == 201
    proposal_id = proposal.json()["proposal_id"]

    approved = client.post(
        f"/api/ontologies/proposals/{proposal_id}/approve",
        json={"reviewer_id": "reviewer_1", "comment": "ok"},
    )
    assert approved.status_code == 200
    assert approved.json()["version"] == "1.1.0"

    diff = client.get("/api/ontologies/api_ont/diff", params={"from_version": "1.0.0", "to_version": "1.1.0"})
    assert diff.status_code == 200
    assert diff.json()["classes"]["added"] == ["Tag"]

    ttl_res = client.get("/api/ontologies/api_ont/export", params={"fmt": "turtle"})
    xml_res = client.get("/api/ontologies/api_ont/export", params={"fmt": "xml"})
    jld_res = client.get("/api/ontologies/api_ont/export", params={"fmt": "json-ld"})
    svg_res = client.get("/api/ontologies/api_ont/export", params={"fmt": "svg"})
    png_res = client.get("/api/ontologies/api_ont/export", params={"fmt": "png"})
    csv_res = client.get("/api/ontologies/api_ont/export", params={"fmt": "csv"})

    assert ttl_res.status_code == 200
    assert isomorphic(Graph().parse(data=ttl_res.text, format="turtle"), Graph().parse(data=xml_res.text, format="xml"))
    assert isomorphic(Graph().parse(data=ttl_res.text, format="turtle"), Graph().parse(data=jld_res.text, format="json-ld"))
    assert svg_res.text.startswith("<svg")
    assert png_res.content.startswith(b"\x89PNG\r\n\x1a\n")
    assert "class,Tag," in csv_res.text

    imported = client.post(
        "/api/ontologies/import",
        json={"ontology_id": "api_ont_copy", "data": ttl_res.text, "fmt": "turtle", "actor_id": "author_2"},
    )
    assert imported.status_code == 201
    reexported = client.get("/api/ontologies/api_ont_copy/export", params={"fmt": "turtle"})
    assert isomorphic(
        Graph().parse(data=ttl_res.text, format="turtle"),
        Graph().parse(data=reexported.text, format="turtle"),
    )
