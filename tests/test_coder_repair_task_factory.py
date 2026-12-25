from uuid import uuid4

import pytest

from foundry.agents.coder_repair_task_factory import CoderRepairTaskFactory
from foundry.schemas.agent_task import AgentRole, AgentTask, TaskStatus
from foundry.schemas.code_artifact import ModuleCodeArtifact
from foundry.schemas.repair_loop import RepairAttempt, RepairFeedback


@pytest.fixture
def repair_case():
    parent = AgentTask(
        assigned_to=AgentRole.CODER,
        status=TaskStatus.COMPLETED,
        description="Implement the balance module.",
        dependencies=[uuid4()],
        input_data={"module_name": "balance", "dependency_artifacts": []},
    )
    artifact = ModuleCodeArtifact(
        task_id=parent.task_id,
        module_name="balance",
        files=[{"file_path": "src/balance.py", "content": "def balance(x): return x\n"}],
    )
    feedback = RepairFeedback(
        source="verification",
        source_task_id=uuid4(),
        check_name="result_non_negative",
        message="balance(-3) returned -3.",
        file_path="src/balance.py",
    )
    attempt = RepairAttempt(
        attempt_number=1,
        parent_artifact_id=artifact.artifact_id,
        feedback=[feedback],
    )
    return parent, artifact, attempt


def test_creates_fresh_pending_task_with_source_and_feedback(repair_case):
    parent, artifact, attempt = repair_case
    original = parent.model_dump()

    task = CoderRepairTaskFactory.create(parent, artifact, attempt)

    assert task.task_id != parent.task_id
    assert task.parent_task_id == parent.task_id
    assert task.status == TaskStatus.PENDING
    assert task.assigned_to == AgentRole.CODER
    assert task.dependencies == parent.dependencies
    assert task.input_data == {
        **parent.input_data,
        "repair_context": {
            "parent_artifact": artifact.model_dump(mode="json"),
            "attempt": attempt.model_dump(mode="json"),
        },
    }
    task.input_data["dependency_artifacts"].append({"changed": True})
    assert parent.model_dump() == original


@pytest.mark.parametrize(
    ("field", "value", "error"),
    [
        ("artifact_id", uuid4(), "different artifact"),
        ("file_path", "src/other.py", "outside the target artifact"),
    ],
)
def test_rejects_feedback_for_another_target(repair_case, field, value, error):
    parent, artifact, attempt = repair_case
    setattr(attempt.feedback[0], field, value)

    with pytest.raises(ValueError, match=error):
        CoderRepairTaskFactory.create(parent, artifact, attempt)