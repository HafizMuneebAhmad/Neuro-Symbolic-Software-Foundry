from uuid import uuid4

import pytest

from foundry.memory.repository import InMemoryMemoryRepository, MemoryRepository
from foundry.schemas.memory_record import MemoryRecord


def test_repository_scopes_records_by_request_before_filtering_by_kind():
    repo: MemoryRepository = InMemoryMemoryRepository()
    first_id, second_id = uuid4(), uuid4()

    def failure(request_id):
        return MemoryRecord(
            request_id=request_id,
            stage="verification",
            kind="failure",
            summary="Verification failed.",
        )

    first = failure(first_id)
    second = failure(second_id)
    repair = MemoryRecord(
        request_id=first_id,
        stage="coding",
        kind="repair",
        summary="Repair queued.",
    )

    for record in (first, second, repair):
        repo.add(record)

    assert repo.records(first_id) == [first, repair]
    assert repo.records(first_id, kind="failure") == [first]
    assert repo.records(second_id) == [second]
    assert repo.records(uuid4()) == []


def test_repository_accepts_replay_and_preserves_original_on_conflict():
    repo: MemoryRepository = InMemoryMemoryRepository()
    record = MemoryRecord(
        request_id=uuid4(),
        stage="coding",
        kind="build",
        summary="Module generated.",
    )

    repo.add(record)
    repo.add(MemoryRecord.model_validate_json(record.model_dump_json()))

    with pytest.raises(ValueError, match="Conflicting memory record ID"):
        repo.add(record.model_copy(update={"summary": "Different event."}))

    assert repo.records(record.request_id) == [record]