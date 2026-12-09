from __future__ import annotations

from uuid import UUID

from kgovern.domain.models.raw_data import RawData


class InMemoryRawDataRepository:
    def __init__(self) -> None:
        self._items: dict[UUID, RawData] = {}

    def add(self, item: RawData) -> RawData:
        self._items[item.id] = item
        return item

    def get(self, item_id: str | UUID, *, include_deleted: bool = False) -> RawData | None:
        try:
            item = self._items.get(UUID(str(item_id)))
        except ValueError:
            return None
        if item is None or (item.deleted_at is not None and not include_deleted):
            return None
        return item

    def latest_by_filename(self, filename: str) -> RawData | None:
        candidates = [item for item in self._items.values() if item.filename == filename]
        return max(candidates, key=lambda item: item.version, default=None)

    def update(self, item: RawData) -> RawData:
        self._items[item.id] = item
        return item

    def all(self) -> list[RawData]:
        return list(self._items.values())

