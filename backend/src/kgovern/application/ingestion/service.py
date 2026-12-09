from __future__ import annotations

import hashlib
import mimetypes
import shutil
import tempfile
from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID

from kgovern.domain.models.parsing import (
    CorrectionDiff,
    ParseAttempt,
    ParsedArtifact,
    ParsedArtifactVersion,
    ParseResult,
)
from kgovern.domain.models.raw_data import (
    ArchiveStatus,
    OwnershipChangeRecord,
    ParseStatus,
    RawData,
    ResumableUploadSession,
)
from kgovern.domain.ports.parser import ParseContext, ParserRegistry
from kgovern.domain.ports.storage import BlobStore, RawDataRepository


class RawDataNotFoundError(LookupError):
    pass


class ContentIntegrityError(ValueError):
    pass


class UploadSessionError(ValueError):
    pass


def _sniff_media_type(sample: bytes) -> str:
    if b"\x00" in sample:
        return "application/octet-stream"
    try:
        sample.decode("utf-8")
        return "text/plain"
    except UnicodeDecodeError:
        return "application/octet-stream"


class IngestionService:
    def __init__(
        self,
        repository: RawDataRepository,
        blob_store: BlobStore,
        *,
        parser_registry: ParserRegistry | None = None,
        staging_root: Path | str | None = None,
    ) -> None:
        self.repository = repository
        self.blob_store = blob_store
        self.parser_registry = parser_registry or ParserRegistry()
        self._staging_root = (
            Path(staging_root)
            if staging_root is not None
            else Path(tempfile.gettempdir()) / "kgovern-upload-staging"
        )
        self.audit_log: list[dict[str, str]] = []
        self._ownership_history: dict[UUID, list[OwnershipChangeRecord]] = {}
        self._artifact_versions: dict[UUID, list[ParsedArtifactVersion]] = {}
        self._parse_attempts: dict[UUID, list[ParseAttempt]] = {}
        self._upload_sessions: dict[UUID, ResumableUploadSession] = {}

    def _register_raw_data(
        self,
        *,
        filename: str,
        content_hash: str,
        size: int,
        overwrite: bool,
        department_id: str | None,
        business_object_id: str | None,
        declared_media_type: str | None,
        detected_media_type: str | None,
        uploader_id: str | None,
    ) -> RawData:
        previous = self.repository.latest_by_filename(filename)
        if previous is not None and not overwrite:
            raise ValueError(f"Raw data '{filename}' already exists")
        archive_status: ArchiveStatus = "archived" if business_object_id else "pending_archive"
        item = RawData(
            filename=filename,
            content_hash=content_hash,
            size=size,
            version=(previous.version + 1 if previous else 1),
            previous_version_id=(previous.id if previous else None),
            department_id=department_id,
            business_object_id=business_object_id,
            archive_status=archive_status,
            declared_media_type=declared_media_type,
            detected_media_type=detected_media_type,
            uploader_id=uploader_id,
        )
        return self.repository.add(item)

    def upload(
        self,
        filename: str,
        content: bytes,
        *,
        overwrite: bool = False,
        department_id: str | None = None,
        business_object_id: str | None = None,
        declared_media_type: str | None = None,
        uploader_id: str | None = None,
    ) -> RawData:
        previous = self.repository.latest_by_filename(filename)
        if previous is not None and not overwrite:
            raise ValueError(f"Raw data '{filename}' already exists")
        content_hash = self.blob_store.put(content)
        detected = mimetypes.guess_type(filename)[0] or _sniff_media_type(content[:4096])
        return self._register_raw_data(
            filename=filename,
            content_hash=content_hash,
            size=len(content),
            overwrite=overwrite,
            department_id=department_id,
            business_object_id=business_object_id,
            declared_media_type=declared_media_type,
            detected_media_type=detected,
            uploader_id=uploader_id,
        )

    def get(self, item_id: str | UUID, *, include_deleted: bool = False) -> RawData:
        item = self.repository.get(item_id, include_deleted=include_deleted)
        if item is None:
            raise RawDataNotFoundError(item_id)
        return item

    def list_raw_data(
        self,
        *,
        archive_status: ArchiveStatus | None = None,
        department_id: str | None = None,
        business_object_id: str | None = None,
        parse_status: ParseStatus | None = None,
        uploader_id: str | None = None,
        include_deleted: bool = False,
    ) -> list[RawData]:
        results: list[RawData] = []
        for item in self.repository.all():
            if item.deleted_at is not None and not include_deleted:
                continue
            if archive_status is not None and item.archive_status != archive_status:
                continue
            if department_id is not None and item.department_id != department_id:
                continue
            if business_object_id is not None and item.business_object_id != business_object_id:
                continue
            if parse_status is not None and item.parse_status != parse_status:
                continue
            if uploader_id is not None and item.uploader_id != uploader_id:
                continue
            results.append(item)
        return results

    def assign_business_object(
        self,
        item_id: str | UUID,
        *,
        business_object_id: str,
        actor_id: str,
        department_id: str | None = None,
        reason: str = "",
    ) -> RawData:
        item = self.get(item_id)
        next_dept = department_id if department_id is not None else item.department_id
        updated = item.model_copy(
            update={
                "business_object_id": business_object_id,
                "department_id": next_dept,
                "archive_status": "archived",
            }
        )
        self.repository.update(updated)
        record = OwnershipChangeRecord(
            raw_data_id=item.id,
            previous_business_object_id=item.business_object_id,
            new_business_object_id=business_object_id,
            previous_department_id=item.department_id,
            new_department_id=next_dept,
            actor_id=actor_id,
            reason=reason,
        )
        self._ownership_history.setdefault(item.id, []).append(record)
        self.audit_log.append(
            {
                "item_id": str(item.id),
                "actor_id": actor_id,
                "reason": reason,
                "action": "assign_business_object",
            }
        )
        return updated

    def ownership_history(self, item_id: str | UUID) -> list[OwnershipChangeRecord]:
        item = self.get(item_id, include_deleted=True)
        return list(self._ownership_history.get(item.id, []))

    def verify_integrity(self, item_id: str | UUID) -> bool:
        item = self.get(item_id, include_deleted=True)
        with self.blob_store.open(item.content_hash) as stream:
            actual = hashlib.file_digest(stream, "sha256").hexdigest()
        if actual != item.content_hash:
            raise ContentIntegrityError(f"Hash mismatch for raw data '{item.id}'")
        return True

    def soft_delete(self, item_id: str | UUID, *, actor_id: str, reason: str) -> RawData:
        item = self.get(item_id, include_deleted=True)
        if item.deleted_at is None:
            item = item.model_copy(update={"deleted_at": datetime.now(timezone.utc)})
            self.repository.update(item)
            self.audit_log.append(
                {"item_id": str(item.id), "actor_id": actor_id, "reason": reason, "action": "soft_delete"}
            )
        return item

    def parse_raw_data(
        self,
        item_id: str | UUID,
        *,
        actor_id: str,
        preferred_parser: str | None = None,
    ) -> ParseResult:
        item = self.get(item_id)
        with self.blob_store.open(item.content_hash) as probe_stream:
            sniffed = _sniff_media_type(probe_stream.read(4096))
        ext_media = mimetypes.guess_type(item.filename)[0]
        warnings: list[str] = []
        if item.declared_media_type and ext_media and item.declared_media_type != ext_media:
            warnings.append(f"media_type_conflict:declared={item.declared_media_type},ext={ext_media}")
        context = ParseContext(
            filename=item.filename,
            declared_media_type=item.declared_media_type,
            sniffed_media_type=sniffed,
            extension_media_type=ext_media,
            warnings=warnings,
        )
        candidates = self.parser_registry.resolve(context, preferred_parser=preferred_parser)
        attempts: list[ParseAttempt] = []

        for plugin in candidates:
            try:
                with self.blob_store.open(item.content_hash) as stream:
                    artifact = plugin.parse(stream, context)
                validated = ParsedArtifact.model_validate(artifact.model_dump())
            except Exception as error:
                attempts.append(
                    ParseAttempt(
                        parser_name=plugin.name,
                        parser_version=plugin.version,
                        tier=plugin.tier,
                        succeeded=False,
                        error=str(error),
                    )
                )
                continue

            attempts.append(
                ParseAttempt(
                    parser_name=plugin.name,
                    parser_version=plugin.version,
                    tier=plugin.tier,
                    succeeded=True,
                )
            )
            existing_versions = self._artifact_versions.setdefault(item.id, [])
            next_ver = len(existing_versions) + 1
            artifact_version = ParsedArtifactVersion(
                raw_data_id=str(item.id),
                version=next_ver,
                artifact=validated,
                created_by=actor_id,
                reason=f"parsed_by:{plugin.name}@{plugin.version}",
                previous_version=existing_versions[-1].version if existing_versions else None,
            )
            existing_versions.append(artifact_version)
            self._parse_attempts.setdefault(item.id, []).extend(attempts)
            self.repository.update(item.model_copy(update={"parse_status": "parsed"}))
            return ParseResult(
                raw_data_id=str(item.id),
                status="parsed",
                artifact_version=artifact_version,
                attempts=attempts,
            )

        self._parse_attempts.setdefault(item.id, []).extend(attempts)
        self.repository.update(item.model_copy(update={"parse_status": "unparsed"}))
        return ParseResult(
            raw_data_id=str(item.id),
            status="unparsed",
            artifact_version=None,
            attempts=attempts,
        )

    def list_artifact_versions(self, item_id: str | UUID) -> list[ParsedArtifactVersion]:
        item = self.get(item_id, include_deleted=True)
        return list(self._artifact_versions.get(item.id, []))

    def correct_artifact(
        self,
        item_id: str | UUID,
        *,
        unit_id: str,
        new_text: str,
        actor_id: str,
        reason: str = "",
    ) -> ParsedArtifactVersion:
        item = self.get(item_id)
        versions = self._artifact_versions.get(item.id, [])
        if not versions:
            raise ValueError(f"No parsed artifact available for raw data '{item.id}'")
        latest = versions[-1]
        updated_artifact = latest.artifact.model_copy(deep=True)
        diff: CorrectionDiff | None = None
        for index, unit in enumerate(updated_artifact.text_units):
            if unit.unit_id == unit_id:
                diff = CorrectionDiff(
                    target_path=f"text_units[{index}].text",
                    before_value=unit.text,
                    after_value=new_text,
                )
                unit.text = new_text
                break
        if diff is None:
            raise KeyError(f"Text unit '{unit_id}' not found in artifact v{latest.version}")
        next_version = ParsedArtifactVersion(
            raw_data_id=str(item.id),
            version=latest.version + 1,
            artifact=updated_artifact,
            created_by=actor_id,
            reason=reason,
            previous_version=latest.version,
            corrections=[diff],
        )
        versions.append(next_version)
        self.audit_log.append(
            {
                "item_id": str(item.id),
                "actor_id": actor_id,
                "reason": reason,
                "action": "correct_artifact",
            }
        )
        return next_version

    def _session_dir(self, session_id: UUID) -> Path:
        return self._staging_root / str(session_id)

    def init_resumable_upload(
        self,
        *,
        filename: str,
        total_size: int,
        total_chunks: int,
        department_id: str | None = None,
        business_object_id: str | None = None,
        declared_media_type: str | None = None,
        uploader_id: str | None = None,
        overwrite: bool = False,
    ) -> ResumableUploadSession:
        previous = self.repository.latest_by_filename(filename)
        if previous is not None and not overwrite:
            raise ValueError(f"Raw data '{filename}' already exists")
        session = ResumableUploadSession(
            filename=filename,
            total_size=total_size,
            total_chunks=total_chunks,
            department_id=department_id,
            business_object_id=business_object_id,
            declared_media_type=declared_media_type,
            uploader_id=uploader_id,
            overwrite=overwrite,
        )
        self._session_dir(session.session_id).mkdir(parents=True, exist_ok=True)
        self._upload_sessions[session.session_id] = session
        return session

    def get_upload_session(self, session_id: str | UUID) -> ResumableUploadSession:
        try:
            key = UUID(str(session_id))
        except ValueError as error:
            raise RawDataNotFoundError(str(session_id)) from error
        session = self._upload_sessions.get(key)
        if session is None:
            raise RawDataNotFoundError(str(session_id))
        return session

    def upload_chunk(self, session_id: str | UUID, chunk_index: int, content: bytes) -> ResumableUploadSession:
        session = self.get_upload_session(session_id)
        if session.status != "in_progress":
            raise UploadSessionError(f"Upload session '{session.session_id}' is not in progress")
        if chunk_index < 0 or chunk_index >= session.total_chunks:
            raise UploadSessionError(f"Chunk index {chunk_index} out of range")
        chunk_path = self._session_dir(session.session_id) / f"{chunk_index:08d}.part"
        tmp_path = self._session_dir(session.session_id) / f"{chunk_index:08d}.tmp"
        tmp_path.write_bytes(content)
        tmp_path.replace(chunk_path)
        uploaded = sorted(set(session.uploaded_chunks) | {chunk_index})
        updated = session.model_copy(update={"uploaded_chunks": uploaded})
        self._upload_sessions[session.session_id] = updated
        return updated

    def complete_resumable_upload(self, session_id: str | UUID) -> RawData:
        session = self.get_upload_session(session_id)
        if session.status != "in_progress":
            raise UploadSessionError(f"Upload session '{session.session_id}' is not in progress")
        expected = list(range(session.total_chunks))
        if session.uploaded_chunks != expected:
            missing = sorted(set(expected) - set(session.uploaded_chunks))
            raise UploadSessionError(f"Missing chunks: {missing}")

        session_dir = self._session_dir(session.session_id)
        probe_sample = (session_dir / f"{0:08d}.part").read_bytes()[:4096]

        def _iter_chunks() -> Iterator[bytes]:
            for idx in range(session.total_chunks):
                with (session_dir / f"{idx:08d}.part").open("rb") as part_file:
                    while True:
                        block = part_file.read(1024 * 1024)
                        if not block:
                            break
                        yield block

        content_hash, actual_size = self.blob_store.put_stream(_iter_chunks())
        if actual_size != session.total_size:
            raise UploadSessionError(f"Uploaded size mismatch: expected {session.total_size}, got {actual_size}")

        detected = mimetypes.guess_type(session.filename)[0] or _sniff_media_type(probe_sample)
        item = self._register_raw_data(
            filename=session.filename,
            content_hash=content_hash,
            size=actual_size,
            overwrite=session.overwrite,
            department_id=session.department_id,
            business_object_id=session.business_object_id,
            declared_media_type=session.declared_media_type,
            detected_media_type=detected,
            uploader_id=session.uploader_id,
        )
        self._upload_sessions[session.session_id] = session.model_copy(
            update={"status": "completed", "raw_data_id": item.id}
        )
        shutil.rmtree(session_dir, ignore_errors=True)
        return item

