from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from uuid import UUID

from kgovern.domain.models.raw_data import RawData
from kgovern.domain.ports.storage import BlobStore, RawDataRepository


class RawDataNotFoundError(LookupError):
    pass


class ContentIntegrityError(ValueError):
    pass


class IngestionService:
    def __init__(self, repository: RawDataRepository, blob_store: BlobStore) -> None:
        self.repository = repository
        self.blob_store = blob_store
        self.audit_log: list[dict[str, str]] = []

    def upload(self, filename: str, content: bytes, *, overwrite: bool = False) -> RawData:
        previous = self.repository.latest_by_filename(filename)
        if previous is not None and not overwrite:
            raise ValueError(f"Raw data '{filename}' already exists")
        content_hash = self.blob_store.put(content)
        item = RawData(
            filename=filename,
            content_hash=content_hash,
            size=len(content),
            version=(previous.version + 1 if previous else 1),
            previous_version_id=(previous.id if previous else None),
        )
        return self.repository.add(item)

    def get(self, item_id: str | UUID, *, include_deleted: bool = False) -> RawData:
        item = self.repository.get(item_id, include_deleted=include_deleted)
        if item is None:
            raise RawDataNotFoundError(item_id)
        return item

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

