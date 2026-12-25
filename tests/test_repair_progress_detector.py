from uuid import uuid4

import pytest

from foundry.core.repair_progress_detector import RepairProgressDetector
from foundry.schemas.code_artifact import ModuleCodeArtifact
from foundry.schemas.repair_loop import RepairAttempt, RepairFeedback


def make_artifact(source):
    return ModuleCodeArtifact(
        task_id=uuid4(),
        module_name="balance",
        files=[{"file_path": "balance.py", "content": source}],
    )


def make_feedback(artifact, message):
    return RepairFeedback(
        source="verification",
        source_task_id=uuid4(),
        artifact_id=artifact.artifact_id,
        file_path="balance.py",
        check_name="non_negative",
        message=message,
    )


@pytest.mark.parametrize(
    ("revised_source", "remaining_failures", "expected"),
    [
        ("def balance(x): return x", ["x=-1", "x=-2"], "unchanged_source"),
        ("def balance(x): return x + 0", ["x=-2", "x=-1"], "repeated_failure"),
        ("def balance(x): return 0 if x == -1 else x", ["x=-2"], None),
        ("def balance(x): return max(0, x)", [], None),
    ],
)
def test_detects_progress_across_revisions(revised_source, remaining_failures, expected):
    parent = make_artifact("def balance(x): return x")
    revised = make_artifact(revised_source)
    attempt = RepairAttempt(
        attempt_number=1,
        parent_artifact_id=parent.artifact_id,
        feedback=[make_feedback(parent, message) for message in ("x=-1", "x=-2")],
    )
    current_feedback = [make_feedback(revised, message) for message in remaining_failures]

    assert RepairProgressDetector.detect(parent, revised, attempt, current_feedback) == expected