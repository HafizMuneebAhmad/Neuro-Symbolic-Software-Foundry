from uuid import UUID

from foundry.schemas.memory_record import MemoryKind, MemoryRecord


class ShortTermBuildMemory:
    def __init__(self, request_id: UUID) -> None:
        self._request_id = request_id
        self._records: dict[UUID, MemoryRecord] = {}

    def add(self, record: MemoryRecord) -> None:
        if record.request_id != self._request_id:
            raise ValueError("Memory record belongs to a different request")

        existing = self._records.get(record.record_id)
        if existing is not None:
            if existing != record:
                raise ValueError("Conflicting memory record ID")
            return

        self._records[record.record_id] = record.model_copy(deep=True)

    def records(self, *, kind: MemoryKind | None = None) -> list[MemoryRecord]:
        """Return records in insertion order."""
        return [
            record.model_copy(deep=True)
            for record in self._records.values()
            if kind is None or record.kind == kind
        ]