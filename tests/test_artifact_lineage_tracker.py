from uuid import uuid4

import pytest

from foundry.agents.coder_repair_task_factory import CoderRepairTaskFactory
from foundry.core.artifact_lineage_tracker import ArtifactLineageTracker
from foundry.schemas.agent_task import AgentRole, AgentTask, TaskStatus
from foundry.schemas.code_artifact import ModuleCodeArtifact
from foundry.schemas.repair_loop import RepairAttempt, RepairFeedback


@pytest.fixture
def original():
    task = AgentTask(
        assigned_to=AgentRole.CODER,
        status=TaskStatus.COMPLETED,
        description="Implement the balance module.",
        input_data={"module_name": "balance"},
    )
    artifact = ModuleCodeArtifact(
        task_id=task.task_id,
        module_name="balance",
        files=[{"file_path": "balance.py", "content": "def balance(x): return x\n"}],
    )
    return task, artifact


def make_revision(parent_task, parent_artifact, number):
    attempt = RepairAttempt(
        attempt_number=number,
        parent_artifact_id=parent_artifact.artifact_id,
        feedback=[
            RepairFeedback(
                source="verification",
                source_task_id=uuid4(),
                check_name="non_negative",
                message="Balance must be non-negative.",
            )
        ],
    )
    task = CoderRepairTaskFactory.create(parent_task, parent_artifact, attempt)
    task.status = TaskStatus.COMPLETED
    artifact = ModuleCodeArtifact(
        task_id=task.task_id,
        module_name=parent_artifact.module_name,
        files=parent_artifact.files,
    )
    return task, artifact


def test_tracks_two_consecutive_revisions(original):
    first_task, first_artifact = make_revision(*original, number=1)
    first = ArtifactLineageTracker.record(first_task, first_artifact)

    second_task, second_artifact = make_revision(first_task, first_artifact, number=2)
    second = ArtifactLineageTracker.record(second_task, second_artifact, previous=first)

    assert first.parent_artifact_id == original[1].artifact_id
    assert second.parent_artifact_id == first.artifact_id
    assert second.parent_task_id == first.task_id
    assert second.artifact_id == second_artifact.artifact_id
    assert second.attempt_number == 2


def test_rejects_previous_revision_from_another_branch(original):
    left = make_revision(*original, number=1)
    right = make_revision(*original, number=1)
    left_revision = ArtifactLineageTracker.record(*left)
    next_task, next_artifact = make_revision(*right, number=2)

    with pytest.raises(ValueError, match="previous revision"):
        ArtifactLineageTracker.record(next_task, next_artifact, previous=left_revision)


def test_rejects_reused_parent_artifact_id(original):
    task, artifact = make_revision(*original, number=1)
    artifact.artifact_id = original[1].artifact_id

    with pytest.raises(ValueError, match="new artifact ID"):
        ArtifactLineageTracker.record(task, artifact)