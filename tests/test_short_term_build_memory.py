from uuid import uuid4

import pytest

from foundry.memory.short_term import ShortTermBuildMemory
from foundry.schemas.memory_record import MemoryRecord


def test_add_preserves_order_and_accepts_an_identical_replay():
    request_id = uuid4()
    memory = ShortTermBuildMemory(request_id)
    build = MemoryRecord(
        request_id=request_id,
        stage="coding",
        kind="build",
        summary="Arithmetic module generated.",
    )
    repair = MemoryRecord(
        request_id=request_id,
        stage="coding",
        kind="repair",
        summary="Repair queued for arithmetic module.",
    )

    memory.add(build)
    memory.add(repair)
    memory.add(MemoryRecord.model_validate_json(build.model_dump_json()))

    assert memory.records() == [build, repair]
    assert memory.records(kind="repair") == [repair]


def test_conflicting_or_foreign_records_cannot_change_stored_memory():
    request_id = uuid4()
    memory = ShortTermBuildMemory(request_id)
    record = MemoryRecord(
        request_id=request_id,
        stage="verification",
        kind="failure",
        summary="Verification failed.",
    )
    memory.add(record)

    record.summary = "Changed after insertion."
    with pytest.raises(ValueError, match="Conflicting memory record ID"):
        memory.add(record)

    foreign = record.model_copy(update={"request_id": uuid4()})
    with pytest.raises(ValueError, match="different request"):
        memory.add(foreign)

    snapshot, = memory.records()
    snapshot.summary = "Changed after reading."

    stored, = memory.records()
    assert stored.record_id == record.record_id
    assert stored.summary == "Verification failed."