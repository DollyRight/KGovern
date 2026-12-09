from __future__ import annotations

import hashlib
import tempfile
from pathlib import Path
from typing import BinaryIO

from kgovern.application.ingestion.service import IngestionService
from kgovern.domain.models.parsing import (
    Locator,
    PageSize,
    ParsedArtifact,
    ParseMetadata,
    StructureNode,
    TextUnit,
)
from kgovern.domain.ports.parser import ParseContext, ParserRegistry
from kgovern.repositories.blob.local_cas import LocalCasBlobStore
from kgovern.repositories.memory.raw_data_repo import InMemoryRawDataRepository
from kgovern.repositories.parsers.csv_table import CsvTableParser
from kgovern.repositories.parsers.plain_text import PlainTextParser


class _AlwaysFailParser:
    name = "broken_specialized"
    version = "0.1.0"
    tier = "specialized"
    supported_media_types = ("application/x-binary-custom",)

    def supports(self, context: ParseContext) -> bool:
        return context.effective_media_type == "application/x-binary-custom"

    def parse(self, stream: BinaryIO, context: ParseContext) -> ParsedArtifact:
        raise RuntimeError("page=1 failed to decode frame")


class _RecoveryBinaryParser:
    name = "recovery_binary"
    version = "2.0.0"
    tier = "specialized"
    supported_media_types = ("application/x-binary-custom",)

    def supports(self, context: ParseContext) -> bool:
        return context.effective_media_type == "application/x-binary-custom"

    def parse(self, stream: BinaryIO, context: ParseContext) -> ParsedArtifact:
        raw = stream.read()
        return ParsedArtifact(
            text_units=[
                TextUnit(
                    unit_id="bin-0",
                    text=f"bytes:{len(raw)}",
                    locator=Locator(kind="binary", page=1),
                )
            ],
            structures=[StructureNode(node_id="b0", kind="binary_frame", unit_ids=["bin-0"])],
            locator=Locator(kind="binary", page=1),
            attachments=[],
            parse_metadata=ParseMetadata(parser_name=self.name, parser_version=self.version, duration_ms=1),
            encoding="binary",
            language="und",
            page_size=PageSize(width=0, height=0),
            unit="byte",
        )


def _make_service(tmp_path: Path) -> tuple[IngestionService, ParserRegistry]:
    registry = ParserRegistry()
    registry.register(CsvTableParser())
    registry.register(PlainTextParser())
    service = IngestionService(
        InMemoryRawDataRepository(),
        LocalCasBlobStore(tmp_path / "blobs"),
        parser_registry=registry,
        staging_root=tmp_path / "staging",
    )
    return service, registry


def test_pending_archive_search_and_assignment_audit_trail(tmp_path: Path) -> None:
    service, _ = _make_service(tmp_path)
    item = service.upload(
        "unassigned.csv",
        b"k,v\na,1\n",
        department_id="dept_alpha",
        uploader_id="user_1",
        declared_media_type="text/csv",
    )
    assert item.archive_status == "pending_archive"
    assert item.business_object_id is None

    found = service.list_raw_data(archive_status="pending_archive", department_id="dept_alpha")
    assert [entry.id for entry in found] == [item.id]

    archived = service.assign_business_object(
        item.id,
        business_object_id="obj_001",
        actor_id="curator_1",
        reason="matched batch record",
    )
    assert archived.archive_status == "archived"
    assert archived.business_object_id == "obj_001"
    assert service.list_raw_data(archive_status="pending_archive") == []
    assert [entry.id for entry in service.list_raw_data(business_object_id="obj_001")] == [item.id]

    history = service.ownership_history(item.id)
    assert len(history) == 1
    assert history[0].previous_business_object_id is None
    assert history[0].new_business_object_id == "obj_001"
    assert history[0].actor_id == "curator_1"


def test_parse_fallback_to_unparsed_then_retry_with_new_parser_and_manual_correction(tmp_path: Path) -> None:
    service, registry = _make_service(tmp_path)
    registry.register(_AlwaysFailParser())

    raw_bytes = b"\x00\x01\x02\x03custom-frame"
    item = service.upload(
        "frame.bin",
        raw_bytes,
        declared_media_type="application/x-binary-custom",
    )

    failed_result = service.parse_raw_data(item.id, actor_id="system")
    assert failed_result.status == "unparsed"
    assert failed_result.artifact_version is None
    assert len(failed_result.attempts) >= 1
    assert failed_result.attempts[0].succeeded is False
    assert service.verify_integrity(item.id) is True
    assert service.get(item.id).parse_status == "unparsed"

    registry.register(_RecoveryBinaryParser())
    retried = service.parse_raw_data(item.id, actor_id="user_2", preferred_parser="recovery_binary")
    assert retried.status == "parsed"
    assert retried.artifact_version is not None
    assert retried.artifact_version.version == 1
    assert retried.artifact_version.artifact.text_units[0].text == f"bytes:{len(raw_bytes)}"
    assert service.get(item.id).parse_status == "parsed"

    corrected = service.correct_artifact(
        item.id,
        unit_id="bin-0",
        new_text="bytes:16;verified",
        actor_id="reviewer_1",
        reason="fix decoded annotation",
    )
    assert corrected.version == 2
    assert corrected.previous_version == 1
    assert corrected.artifact.text_units[0].text == "bytes:16;verified"
    assert corrected.corrections[0].before_value == f"bytes:{len(raw_bytes)}"
    assert corrected.corrections[0].after_value == "bytes:16;verified"

    versions = service.list_artifact_versions(item.id)
    assert [ver.version for ver in versions] == [1, 2]
    assert versions[0].artifact.text_units[0].text == f"bytes:{len(raw_bytes)}"


def test_resumable_upload_over_500mb_matches_single_pass_sha256() -> None:
    with tempfile.TemporaryDirectory(prefix="kgovern_t004_500mb_") as tmp_dir:
        tmp_path = Path(tmp_dir)
        service, _ = _make_service(tmp_path)

        chunk_size = 16 * 1024 * 1024
        total_chunks = 32
        total_size = chunk_size * total_chunks
        assert total_size > 500 * 1024 * 1024

        expected_hasher = hashlib.sha256()
        block_1m = b"A" * (1024 * 1024)
        chunk_template = block_1m * 16

        session = service.init_resumable_upload(
            filename="large_capture.dat",
            total_size=total_size,
            total_chunks=total_chunks,
            department_id="dept_alpha",
            uploader_id="user_large",
        )

        for index in range(total_chunks // 2):
            chunk = bytes([65 + (index % 26)]) + chunk_template[1:]
            expected_hasher.update(chunk)
            service.upload_chunk(session.session_id, index, chunk)

        status_mid = service.get_upload_session(session.session_id)
        assert len(status_mid.uploaded_chunks) == total_chunks // 2
        assert status_mid.status == "in_progress"

        for index in range(total_chunks // 2, total_chunks):
            chunk = bytes([65 + (index % 26)]) + chunk_template[1:]
            expected_hasher.update(chunk)
            service.upload_chunk(session.session_id, index, chunk)

        completed = service.complete_resumable_upload(session.session_id)
        assert completed.size == total_size
        assert completed.content_hash == expected_hasher.hexdigest()
        assert service.verify_integrity(completed.id) is True
