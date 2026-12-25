import pytest

from foundry.core.repair_attempt_policy import RepairAttemptPolicy
from foundry.schemas.agent_task import AgentRole, AgentTask, TaskStatus


@pytest.mark.parametrize(
    ("limit", "expected"),
    [(0, False), (1, True)],
)
def test_budget_before_first_repair(limit, expected):
    policy = RepairAttemptPolicy(max_repair_attempts=limit)

    assert policy.allows_repair({}) is expected


def test_counts_each_submitted_repair_once_across_modules():
    policy = RepairAttemptPolicy(max_repair_attempts=2)
    original = AgentTask(
        assigned_to=AgentRole.CODER,
        description="Implement the balance module.",
        input_data={"module_name": "balance"},
        status=TaskStatus.COMPLETED,
    )
    failed_repair = AgentTask(
        assigned_to=AgentRole.CODER,
        description="Repair the balance module.",
        input_data={"module_name": "balance", "repair_context": {}},
        parent_task_id=original.task_id,
        status=TaskStatus.FAILED,
        retry_count=3,
    )
    tasks = {str(task.task_id): task for task in (original, failed_repair)}

    assert policy.allows_repair(tasks)

    pending_repair = AgentTask(
        assigned_to=AgentRole.CODER,
        description="Repair the ledger module.",
        input_data={"module_name": "ledger", "repair_context": {}},
    )
    tasks[str(pending_repair.task_id)] = pending_repair

    assert not policy.allows_repair(tasks)