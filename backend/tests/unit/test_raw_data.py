from __future__ import annotations

import hashlib
from concurrent.futures import ThreadPoolExecutor

import pytest

from kgovern.application.ingestion.service import (
    ContentIntegrityError,
    IngestionService,
    RawDataNotFoundError,
)
from kgovern.repositories.blob.local_cas import LocalCasBlobStore
from kgovern.repositories.memory.raw_data_repo import InMemoryRawDataRepository


@pytest.fixture
def service(tmp_path):
    return IngestionService(
        repository=InMemoryRawDataRepository(), blob_store=LocalCasBlobStore(tmp_path)
    )


def test_upload_query_and_verify_hash(service):
    item = service.upload("a.txt", b"hello")
    assert item.content_hash == hashlib.sha256(b"hello").hexdigest()
    assert service.get(item.id).id == item.id
    assert service.verify_integrity(item.id) is True


def test_cas_is_immutable_and_detects_mutation(service):
    item = service.upload("a.txt", b"hello")
    service.blob_store.path_for(item.content_hash).write_bytes(b"changed")
    with pytest.raises(ContentIntegrityError):
        service.verify_integrity(item.id)


def test_overwrite_creates_version_and_preserves_old(service):
    first = service.upload("a.txt", b"one")
    second = service.upload("a.txt", b"two", overwrite=True)
    assert second.version == 2
    assert second.previous_version_id == first.id
    assert service.get(first.id).content_hash != second.content_hash
    assert service.verify_integrity(first.id)


def test_soft_delete_is_traceable(service):
    item = service.upload("a.txt", b"hello")
    deleted = service.soft_delete(item.id, actor_id="tester", reason="retired")
    assert deleted.deleted_at is not None
    assert service.get(item.id, include_deleted=True).deleted_at is not None
    with pytest.raises(RawDataNotFoundError):
        service.get(item.id)
    assert service.audit_log[-1]["actor_id"] == "tester"


def test_upload_after_soft_delete_advances_version_and_links_deleted_previous(service):
    first = service.upload("a.txt", b"v1")
    service.soft_delete(first.id, actor_id="tester", reason="retired")

    with pytest.raises(ValueError, match="already exists"):
        service.upload("a.txt", b"v2")

    second = service.upload("a.txt", b"v2", overwrite=True)
    assert second.version == 2
    assert second.previous_version_id == first.id
    assert service.get(first.id, include_deleted=True).version == 1


def test_cas_put_rejects_corrupted_existing_blob(tmp_path):
    store = LocalCasBlobStore(tmp_path)
    content = b"immutable-payload"
    digest = store.put(content)
    store.path_for(digest).write_bytes(b"corrupted")

    with pytest.raises(ValueError, match="hash mismatch"):
        store.put(content)


def test_cas_concurrent_puts_use_unique_temp_files_without_conflict(tmp_path):
    store = LocalCasBlobStore(tmp_path)
    content = b"concurrent-payload"

    with ThreadPoolExecutor(max_workers=8) as pool:
        hashes = list(pool.map(lambda _: store.put(content), range(16)))

    assert set(hashes) == {hashlib.sha256(content).hexdigest()}
    with store.open(hashes[0]) as stream:
        assert stream.read() == content


@pytest.mark.parametrize(
    "bad_hash",
    [
        "../etc/passwd",
        "../../" + "a" * 58,
        "A" * 64,
        "deadbeef",
        "a" * 63 + "/",
        "a" * 64 + "\x00",
    ],
)
def test_cas_rejects_invalid_or_traversal_hashes(tmp_path, bad_hash):
    store = LocalCasBlobStore(tmp_path)
    with pytest.raises(ValueError, match="Invalid SHA-256 content hash"):
        store.path_for(bad_hash)
    with pytest.raises(ValueError, match="Invalid SHA-256 content hash"):
        store.open(bad_hash)
