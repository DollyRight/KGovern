from __future__ import annotations

import hashlib
from pathlib import Path

from fastapi.testclient import TestClient

from kgovern.interfaces.web.app import create_app


def test_ingestion_api_resumable_upload_archive_parse_and_correction(tmp_path: Path) -> None:
    repo_root = Path(__file__).resolve().parents[3]
    client = TestClient(create_app(root=repo_root, blob_root=tmp_path / "blobs"))

    parsers = client.get("/api/parsers").json()
    assert {item["name"] for item in parsers} >= {"csv_table", "plain_text"}

    part_0 = b"k,v\nalpha,10\n"
    part_1 = b"beta,20\n"
    full = part_0 + part_1

    init_res = client.post(
        "/api/raw-data/uploads",
        json={
            "filename": "metrics.csv",
            "total_size": len(full),
            "total_chunks": 2,
            "department_id": "dept_1",
            "declared_media_type": "text/csv",
            "uploader_id": "u1",
        },
    )
    assert init_res.status_code == 201
    session_id = init_res.json()["session_id"]

    assert client.put(
        f"/api/raw-data/uploads/{session_id}/chunks/0",
        files={"file": ("part0", part_0, "application/octet-stream")},
    ).status_code == 200
    assert client.get(f"/api/raw-data/uploads/{session_id}").json()["uploaded_chunks"] == [0]

    assert client.put(
        f"/api/raw-data/uploads/{session_id}/chunks/1",
        files={"file": ("part1", part_1, "application/octet-stream")},
    ).status_code == 200

    completed = client.post(f"/api/raw-data/uploads/{session_id}/complete")
    assert completed.status_code == 201
    item_id = completed.json()["id"]
    assert completed.json()["content_hash"] == hashlib.sha256(full).hexdigest()
    assert completed.json()["archive_status"] == "pending_archive"

    pending_list = client.get("/api/raw-data", params={"archive_status": "pending_archive"}).json()
    assert [entry["id"] for entry in pending_list] == [item_id]

    assigned = client.post(
        f"/api/raw-data/{item_id}/assign",
        json={"business_object_id": "obj_99", "actor_id": "curator", "reason": "archive"},
    )
    assert assigned.status_code == 200
    assert assigned.json()["archive_status"] == "archived"
    assert len(client.get(f"/api/raw-data/{item_id}/ownership-history").json()) == 1

    parsed = client.post(f"/api/raw-data/{item_id}/parse", json={"actor_id": "curator"})
    assert parsed.status_code == 200
    assert parsed.json()["status"] == "parsed"
    first_unit_id = parsed.json()["artifact_version"]["artifact"]["text_units"][0]["unit_id"]

    corrected = client.post(
        f"/api/raw-data/{item_id}/artifacts/correct",
        json={"unit_id": first_unit_id, "new_text": "alpha_fixed", "actor_id": "curator", "reason": "fix typo"},
    )
    assert corrected.status_code == 201
    assert corrected.json()["version"] == 2
    versions = client.get(f"/api/raw-data/{item_id}/artifacts").json()
    assert [ver["version"] for ver in versions] == [1, 2]
