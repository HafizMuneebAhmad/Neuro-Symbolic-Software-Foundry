from uuid import uuid4

import pytest
from pydantic import ValidationError

from foundry.schemas.repair_loop import RepairAttempt, RepairFeedback


def test_repair_attempt_preserves_report_and_artifact_identity():
    task_id = uuid4()
    artifact_id = uuid4()

    attempt = RepairAttempt(
        attempt_number=1,
        parent_artifact_id=artifact_id,
        feedback=[
            RepairFeedback(
                source="verification",
                source_task_id=task_id,
                artifact_id=artifact_id,
                check_name="non_negative_balance",
                message="Expected balance >= 0, observed -1.",
            )
        ],
    )

    restored = RepairAttempt.model_validate_json(attempt.model_dump_json())

    assert restored == attempt
    assert restored.feedback[0].source_task_id == task_id
    assert restored.feedback[0].artifact_id == restored.parent_artifact_id


def test_repair_attempt_requires_positive_number_and_feedback():
    with pytest.raises(ValidationError) as exc:
        RepairAttempt(
            attempt_number=0,
            parent_artifact_id=uuid4(),
            feedback=[],
        )

    assert {error["loc"] for error in exc.value.errors()} == {
        ("attempt_number",),
        ("feedback",),
    }