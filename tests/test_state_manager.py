import pytest

from foundry.graph.state_manager import FoundryStateManager

from foundry.schemas.agent_task import (
    AgentTask,
    AgentRole,
    TaskStatus
)

from foundry.schemas.agent_result import (
    AgentResult,
    AgentResultStatus
)

from foundry.graph.workflow import (
    WorkflowStage,
    WorkflowStatus
)


def create_task():

    return AgentTask(
        assigned_to=AgentRole.CODER,
        description="Implement authentication module",
        input_data={"language": "python"},
        status=TaskStatus.RUNNING
    )


def create_result(task):

    return AgentResult(
        task_id=task.task_id,
        agent=AgentRole.CODER,
        status=AgentResultStatus.SUCCESS,
        output_data={"file": "auth.py"},
        execution_time_ms=120
    )


def create_state(task):

    return {
        "tasks": {
            str(task.task_id): task
        },
        "agent_results": {},
        "current_stage": "coding",
        "workflow_status": "running"
    }


def test_task_registration():

    task = create_task()

    update = FoundryStateManager.update_task(
        {"tasks": {}},
        task
    )

    assert str(task.task_id) in update["tasks"]


def test_agent_result_registration():

    task = create_task()
    result = create_result(task)

    update = FoundryStateManager.update_agent_result(
        {"agent_results": {}},
        result
    )

    assert str(result.result_id) in update["agent_results"]


def test_successful_task_synchronization():

    task = create_task()
    result = create_result(task)

    update = FoundryStateManager.synchronize_task_result(
        create_state(task),
        result
    )

    updated_task = update["tasks"][str(task.task_id)]

    assert updated_task.status == TaskStatus.COMPLETED


def test_result_agent_mismatch():

    task = create_task()

    result = AgentResult(
        task_id=task.task_id,
        agent=AgentRole.VERIFIER,
        status=AgentResultStatus.SUCCESS,
        execution_time_ms=100
    )

    with pytest.raises(ValueError):

        FoundryStateManager.synchronize_task_result(
            create_state(task),
            result
        )


def test_missing_task_rejected():

    task = create_task()
    result = create_result(task)

    with pytest.raises(ValueError):

        FoundryStateManager.synchronize_task_result(
            {"tasks": {}, "agent_results": {}},
            result
        )


def test_stage_transition():

    update = FoundryStateManager.transition_stage(
        {"current_stage": "coding"},
        WorkflowStage.VERIFICATION
    )

    assert update["current_stage"] == "verification"


def test_invalid_stage_transition():

    with pytest.raises(ValueError):

        FoundryStateManager.transition_stage(
            {"current_stage": "coding"},
            WorkflowStage.COMPLETED
        )


def test_status_transition():

    update = FoundryStateManager.transition_status(
        {"workflow_status": "running"},
        WorkflowStatus.WAITING_FOR_APPROVAL
    )

    assert update["workflow_status"] == "waiting_for_approval"