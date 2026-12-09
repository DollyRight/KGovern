from __future__ import annotations

from collections.abc import Generator

import pytest
from rdflib import Graph

from scripts.poc_t001.terminusdb_harness import (
    TerminusClient,
    TerminusContainer,
    export_bundle_and_import_into_empty_db,
)

ORG = "admin"
SOURCE_DB = "kgovern_poc_src"
RESTORED_DB = "kgovern_poc_restored"

SCHEMA_CLASSES = [
    {
        "@type": "Class",
        "@id": "GammaNode",
        "@key": {"@type": "Lexical", "@fields": ["code"]},
        "code": "xsd:string",
        "category": "xsd:string",
    },
    {
        "@type": "Class",
        "@id": "BetaNode",
        "@key": {"@type": "Lexical", "@fields": ["code"]},
        "code": "xsd:string",
        "links_gamma": "GammaNode",
    },
    {
        "@type": "Class",
        "@id": "AlphaNode",
        "@key": {"@type": "Lexical", "@fields": ["code"]},
        "code": "xsd:string",
        "revision_tag": "xsd:string",
        "note": "xsd:string",
        "links_beta": "BetaNode",
    },
]

TWO_HOP_WOQL = {
    "@type": "And",
    "and": [
        {
            "@type": "Triple",
            "subject": {"@type": "NodeValue", "variable": "Alpha"},
            "predicate": {"@type": "NodeValue", "node": "rdf:type"},
            "object": {"@type": "Value", "node": "@schema:AlphaNode"},
        },
        {
            "@type": "Triple",
            "subject": {"@type": "NodeValue", "variable": "Alpha"},
            "predicate": {"@type": "NodeValue", "node": "@schema:code"},
            "object": {"@type": "Value", "data": {"@type": "xsd:string", "@value": "A1"}},
        },
        {
            "@type": "Triple",
            "subject": {"@type": "NodeValue", "variable": "Alpha"},
            "predicate": {"@type": "NodeValue", "node": "@schema:links_beta"},
            "object": {"@type": "Value", "variable": "Beta"},
        },
        {
            "@type": "Triple",
            "subject": {"@type": "NodeValue", "variable": "Beta"},
            "predicate": {"@type": "NodeValue", "node": "@schema:links_gamma"},
            "object": {"@type": "Value", "variable": "Gamma"},
        },
        {
            "@type": "Triple",
            "subject": {"@type": "NodeValue", "variable": "Gamma"},
            "predicate": {"@type": "NodeValue", "node": "@schema:code"},
            "object": {"@type": "Value", "variable": "GammaCode"},
        },
    ],
}


@pytest.fixture(scope="module")
def poc_env() -> Generator[dict[str, object], None, None]:
    source = TerminusContainer(name="kgovern_t001_src", port=16363)
    target = TerminusContainer(name="kgovern_t001_dst", port=16364)
    source.start()
    target.start()
    source_client = TerminusClient(source.base_url)
    target_client = TerminusClient(target.base_url)
    try:
        source_client.create_db(ORG, SOURCE_DB, label="KGovern T001 Source")
        source_client.insert_documents(
            ORG,
            SOURCE_DB,
            SCHEMA_CLASSES,
            graph_type="schema",
            author="poc_architect",
            message="[P-POC-000] init 3-class schema",
        )
        source_client.insert_documents(
            ORG,
            SOURCE_DB,
            [
                {"@type": "GammaNode", "code": "G1", "category": "primary"},
                {"@type": "GammaNode", "code": "G2", "category": "distractor"},
                {"@type": "BetaNode", "code": "B1", "links_gamma": "GammaNode/G1"},
                {"@type": "BetaNode", "code": "B2", "links_gamma": "GammaNode/G2"},
                {
                    "@type": "AlphaNode",
                    "code": "A1",
                    "revision_tag": "v1",
                    "note": "initial state",
                    "links_beta": "BetaNode/B1",
                },
                {
                    "@type": "AlphaNode",
                    "code": "A2",
                    "revision_tag": "v1",
                    "note": "distractor alpha",
                    "links_beta": "BetaNode/B2",
                },
            ],
            author="poc_engineer",
            message="[P-POC-001] insert v1 entities",
        )
        for rev_tag, note_text, proposal_no in (
            ("v2", "second revision", "002"),
            ("v3", "third revision", "003"),
        ):
            source_client.replace_document(
                ORG,
                SOURCE_DB,
                {
                    "@id": "AlphaNode/A1",
                    "@type": "AlphaNode",
                    "code": "A1",
                    "revision_tag": rev_tag,
                    "note": note_text,
                    "links_beta": "BetaNode/B1",
                },
                author="poc_engineer",
                message=f"[P-POC-{proposal_no}] update AlphaNode/A1 to {rev_tag}",
            )
        yield {
            "source": source,
            "target": target,
            "source_client": source_client,
            "target_client": target_client,
        }
    finally:
        source_client.close()
        target_client.close()
        source.stop()
        target.stop()


def test_gate1_store_and_two_hop_query(poc_env: dict[str, object]) -> None:
    source_client: TerminusClient = poc_env["source_client"]  # type: ignore[assignment]
    result = source_client.run_woql(ORG, SOURCE_DB, TWO_HOP_WOQL)
    assert result["api:status"] == "api:success"
    bindings = result["bindings"]
    assert len(bindings) == 1
    row = bindings[0]
    assert row["Alpha"] == "AlphaNode/A1"
    assert row["Beta"] == "BetaNode/B1"
    assert row["Gamma"] == "GammaNode/G1"
    assert row["GammaCode"]["@value"] == "G1"


def test_gate2_three_revisions_time_travel(poc_env: dict[str, object]) -> None:
    source_client: TerminusClient = poc_env["source_client"]  # type: ignore[assignment]
    commits = source_client.list_commits(ORG, SOURCE_DB)
    message_to_commit = {commit["message"]: commit["identifier"] for commit in commits}

    expected_revisions = [
        ("[P-POC-001] insert v1 entities", "v1", "initial state"),
        ("[P-POC-002] update AlphaNode/A1 to v2", "v2", "second revision"),
        ("[P-POC-003] update AlphaNode/A1 to v3", "v3", "third revision"),
    ]
    for commit_msg, expected_tag, expected_note in expected_revisions:
        assert commit_msg in message_to_commit, f"missing commit {commit_msg}"
        commit_id = message_to_commit[commit_msg]
        doc = source_client.get_document_at_commit(ORG, SOURCE_DB, commit_id, "AlphaNode/A1")
        assert doc["revision_tag"] == expected_tag
        assert doc["note"] == expected_note
        assert doc["links_beta"] == "BetaNode/B1"


def test_gate3_full_export_and_import_preserves_history(poc_env: dict[str, object]) -> None:
    source: TerminusContainer = poc_env["source"]  # type: ignore[assignment]
    target: TerminusContainer = poc_env["target"]  # type: ignore[assignment]
    source_client: TerminusClient = poc_env["source_client"]  # type: ignore[assignment]
    target_client: TerminusClient = poc_env["target_client"]  # type: ignore[assignment]

    bundle_size = export_bundle_and_import_into_empty_db(source, target, SOURCE_DB, RESTORED_DB, org=ORG)
    assert bundle_size > 0

    src_commits = source_client.list_commits(ORG, SOURCE_DB)
    dst_commits = target_client.list_commits(ORG, RESTORED_DB)

    assert [(c["identifier"], c["message"], c["author"]) for c in dst_commits] == [
        (c["identifier"], c["message"], c["author"]) for c in src_commits
    ]

    for commit in src_commits:
        if "init 3-class schema" in commit["message"]:
            continue
        cid = commit["identifier"]
        src_doc = source_client.get_document_at_commit(ORG, SOURCE_DB, cid, "AlphaNode/A1")
        dst_doc = target_client.get_document_at_commit(ORG, RESTORED_DB, cid, "AlphaNode/A1")
        assert dst_doc == src_doc

    restored_two_hop = target_client.run_woql(ORG, RESTORED_DB, TWO_HOP_WOQL)
    assert restored_two_hop["api:status"] == "api:success"
    assert len(restored_two_hop["bindings"]) == 1
    assert restored_two_hop["bindings"][0]["Gamma"] == "GammaNode/G1"


def test_gate3_supplement_turtle_dump_parses_with_rdflib(poc_env: dict[str, object]) -> None:
    source: TerminusContainer = poc_env["source"]  # type: ignore[assignment]
    source_client: TerminusClient = poc_env["source_client"]  # type: ignore[assignment]

    head_dump = source.exec_cli("triples", "dump", f"{ORG}/{SOURCE_DB}/local/branch/main/instance")
    head_graph = Graph()
    head_graph.parse(data=head_dump.stdout, format="turtle")
    assert len(head_graph) > 0
    assert "v3" in head_dump.stdout

    commits = source_client.list_commits(ORG, SOURCE_DB)
    v1_commit_id = next(c["identifier"] for c in commits if c["message"] == "[P-POC-001] insert v1 entities")
    v1_dump = source.exec_cli("triples", "dump", f"{ORG}/{SOURCE_DB}/local/commit/{v1_commit_id}/instance")
    v1_graph = Graph()
    v1_graph.parse(data=v1_dump.stdout, format="turtle")
    assert len(v1_graph) > 0
    assert "v1" in v1_dump.stdout
    assert "v3" not in v1_dump.stdout
