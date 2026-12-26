from threading import Lock
from typing import Protocol
from uuid import UUID

from foundry.memory.short_term import ShortTermBuildMemory
from foundry.schemas.memory_record import MemoryKind, MemoryRecord


class MemoryRepository(Protocol):
    def add(self, record: MemoryRecord) -> None: ...

    def records(
        self,
        request_id: UUID,
        *,
        kind: MemoryKind | None = None,
    ) -> list[MemoryRecord]: ...


class InMemoryMemoryRepository:
    def __init__(self) -> None:
        self._builds: dict[UUID, ShortTermBuildMemory] = {}
        self._lock = Lock()

    def add(self, record: MemoryRecord) -> None:
        with self._lock:
            memory = self._builds.get(record.request_id)
            if memory is None:
                memory = ShortTermBuildMemory(record.request_id)
                self._builds[record.request_id] = memory

            memory.add(record)

    def records(
        self,
        request_id: UUID,
        *,
        kind: MemoryKind | None = None,
    ) -> list[MemoryRecord]:
        with self._lock:
            memory = self._builds.get(request_id)
            if memory is None:
                return []

            return memory.records(kind=kind)