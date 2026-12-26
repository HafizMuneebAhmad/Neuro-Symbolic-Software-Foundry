from uuid import uuid4

import pytest
from pydantic import ValidationError

from foundry.graph.workflow import WorkflowStage
from foundry.schemas.failure_pattern import FailurePattern
from foundry.schemas.memory_record import MemoryRecord


def test_pattern_preserves_source_identity_after_json_round_trip():
    event = MemoryRecord(
        request_id=uuid4(),
        stage=WorkflowStage.VERIFICATION,
        kind="counterexample",
        summary="increment(0) returned 0.",
    )
    pattern = FailurePattern(
        request_id=event.request_id,
        stage=event.stage,
        summary="Increment returns the input without adding one.",
        source_record_ids=(event.record_id,),
    )

    restored = FailurePattern.model_validate_json(pattern.model_dump_json())

    assert restored == pattern
    assert restored.request_id == event.request_id
    assert restored.source_record_ids == (event.record_id,)
    assert restored.resolution is None


def test_pattern_requires_at_least_one_source_and_rejects_duplicates():
    record_id = uuid4()
    fields = {
        "request_id": uuid4(),
        "stage": WorkflowStage.CODING,
        "summary": "Generated module is missing a declared interface.",
    }

    with pytest.raises(ValidationError) as missing:
        FailurePattern(**fields, source_record_ids=())

    assert missing.value.errors()[0]["loc"] == ("source_record_ids",)

    with pytest.raises(ValidationError, match="Duplicate source memory record IDs"):
        FailurePattern(**fields, source_record_ids=(record_id, record_id))