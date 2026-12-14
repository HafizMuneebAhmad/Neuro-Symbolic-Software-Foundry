from foundry.graph.state import (
    FoundryState,
    merge_records
)

from foundry.schemas.agent_task import (
    AgentTask,
    AgentRole
)


def test_merge_records():

    existing = {
        "task_1": "completed"
    }

    updates = {
        "task_2": "pending"
    }

    result = merge_records(existing, updates)

    assert result == {
        "task_1": "completed",
        "task_2": "pending"
    }


def test_merge_records_updates_existing_key():

    existing = {
        "task_1": "pending"
    }

    updates = {
        "task_1": "completed"
    }

    result = merge_records(existing, updates)

    assert result["task_1"] == "completed"


def test_foundry_state_structure():

    state: FoundryState = {
        "current_stage": "architecture",
        "workflow_status": "running",
        "retry_count": 0,
        "errors": [],
        "tasks": {},
        "agent_results": {},
        "verification_reports": {},
        "human_approved": None
    }

    assert state["current_stage"] == "architecture"
    assert state["workflow_status"] == "running"


def test_task_storage():

    task = AgentTask(
        assigned_to=AgentRole.CODER,
        description="Implement authentication module",
        input_data={"language": "python"}
    )

    state: FoundryState = {
        "tasks": {
            str(task.task_id): task
        }
    }

    assert str(task.task_id) in state["tasks"]