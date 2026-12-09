from copy import deepcopy
from pathlib import Path

from fastapi.testclient import TestClient

from kgovern.interfaces.web.app import create_app

DATASET = {
    "id": "75110000050001381XW1100HN7FYS9X7",
    "name": "城市道路场景目标检测高质量数据集",
    "hash_value": "b7e3a1f92c804d6e5f1b3c8a2d9e0f47a6c5b4d3e2f1a0b9c8d7e6f5a4b3c2d1",
    "type": "行业通识数据集",
    "modality": ["image"],
    "language": ["zh"],
    "technology": ["计算机视觉"],
    "task": ["目标检测"],
    "phase": ["微调"],
    "storage_footprint": 53687091200,
    "sample_number": 120000,
    "release_time": "2025-04-01",
    "last_modified_time": "2025-05-30",
    "version": "1.0.0",
    "license": "商业授权",
    "quality_information": "满足TC609-5-2025-04的要求",
    "description": "数据集说明",
}


def test_web_api_roundtrip_for_modules_raw_data_and_export(tmp_path: Path) -> None:
    repo_root = Path(__file__).resolve().parents[3]
    client = TestClient(create_app(root=repo_root, blob_root=tmp_path / "blobs"))

    assert set(client.get("/api/modules").json()) == {"core", "annotation", "metadata"}

    registered = client.post(
        "/api/modules",
        json={
            "id": "runtime_custom",
            "version": "1.0.0",
            "namespace": "urn:kgovern:schema:runtime_custom:",
            "depends_on": ["core"],
            "classes": [
                {
                    "name": "CustomItem",
                    "parent": "core:Entity",
                    "fields": [{"name": "code", "type": "string", "obligation": "M"}],
                }
            ],
        },
    )
    assert registered.status_code == 201
    assert "runtime_custom" in registered.json()
    assert client.get("/api/modules/runtime_custom/classes/CustomItem/schema").json()["required"] == ["code"]

    uploaded = client.post("/api/raw-data", files={"file": ("doc.txt", b"hello", "text/plain")})
    assert uploaded.status_code == 201
    item_id = uploaded.json()["id"]
    assert client.get(f"/api/raw-data/{item_id}").json()["content_hash"]
    assert client.post(f"/api/raw-data/{item_id}/verify").json() == {"valid": True}
    assert client.post(f"/api/raw-data/{item_id}/delete", json={"actor_id": "u1", "reason": "obsolete"}).status_code == 200
    assert client.get(f"/api/raw-data/{item_id}").status_code == 404
    assert client.get(f"/api/raw-data/{item_id}?include_deleted=true").json()["deleted_at"] is not None

    exported = client.post("/api/datasets/export", json={"metadata": deepcopy(DATASET), "samples": []})
    assert exported.status_code == 200
    assert exported.json()["validation_report"]["valid"] is True
