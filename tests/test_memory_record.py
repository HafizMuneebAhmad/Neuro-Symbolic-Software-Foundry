from datetime import datetime
from uuid import uuid4

import pytest
from pydantic import ValidationError

from foundry.graph.workflow import WorkflowStage
from foundry.schemas.memory_record import MemoryRecord


def test_json_round_trip_preserves_event_and_source_ids():
    fields = {
        "request_id": uuid4(),
        "stage": WorkflowStage.VERIFICATION,
        "kind": "counterexample",
        "summary": "Increment returned the original input.",
        "task_id": uuid4(),
        "artifact_id": uuid4(),
    }
    record = MemoryRecord(**fields)

    restored = MemoryRecord.model_validate_json(record.model_dump_json())

    assert restored == record
    assert record.record_id != MemoryRecord(**fields).record_id
    assert record.created_at.utcoffset() is not None


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("request_id", None),
        ("stage", "unknown"),
        ("kind", "unknown"),
        ("summary", "   "),
        ("created_at", datetime(2026, 1, 1)),
    ],
)
def test_invalid_event_fields_are_rejected(field, value):
    fields = {
        "request_id": uuid4(),
        "stage": "coding",
        "kind": "repair",
        "summary": "Repair queued.",
    }
    fields[field] = value

    with pytest.raises(ValidationError) as exc:
        MemoryRecord(**fields)

    assert exc.value.errors()[0]["loc"] == (field,)