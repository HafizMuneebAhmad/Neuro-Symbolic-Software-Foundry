import pytest

from uuid import uuid4
from copy import deepcopy

from foundry.graph.state_validator import FoundryStateValidator
from foundry.graph.state_factory import FoundryStateFactory

from foundry.schemas.requirements import RequirementInput

from foundry.schemas.agent_task import (
    AgentTask,
    AgentRole,
    TaskStatus
)

from foundry.schemas.agent_result import (
    AgentResult,
    AgentResultStatus
)


@pytest.fixture
def state():

    requirement = RequirementInput(
        description="Build a secure authentication system",
        acceptance_criteria=["Authentication must be secure"]
    )

    return FoundryStateFactory.create_initial_state(
        requirement
    )


@pytest.fixture
def task():

    return AgentTask(
        assigned_to=AgentRole.CODER,
        description="Implement authentication module",
        input_data={},
        status=TaskStatus.COMPLETED
    )


@pytest.fixture
def result(task):

    return AgentResult(
        task_id=task.task_id,
        agent=AgentRole.CODER,
        status=AgentResultStatus.SUCCESS,
        execution_time_ms=100
    )


def test_valid_initial_state(state):

    FoundryStateValidator.validate(state)


def test_valid_execution_records(state, task, result):

    state["tasks"][str(task.task_id)] = task
    state["agent_results"][str(result.result_id)] = result

    FoundryStateValidator.validate(state)


def test_orphan_result(state, result):

    state["agent_results"][str(result.result_id)] = result

    with pytest.raises(ValueError, match="Orphan"):

        FoundryStateValidator.validate(state)


def test_missing_dependency(state, task):

    task.dependencies = [uuid4()]

    state["tasks"][str(task.task_id)] = task

    with pytest.raises(ValueError, match="Missing dependency"):

        FoundryStateValidator.validate(state)


def test_duplicate_successful_result(state, task, result):

    duplicate = deepcopy(result)
    duplicate.result_id = uuid4()

    state["tasks"][str(task.task_id)] = task

    state["agent_results"] = {
        str(result.result_id): result,
        str(duplicate.result_id): duplicate
    }

    with pytest.raises(ValueError, match="Duplicate"):

        FoundryStateValidator.validate(state)


def test_agent_mismatch(state, task, result):

    result.agent = AgentRole.VERIFIER

    state["tasks"][str(task.task_id)] = task
    state["agent_results"][str(result.result_id)] = result

    with pytest.raises(ValueError, match="assignment mismatch"):

        FoundryStateValidator.validate(state)


def test_completed_task_without_result(state, task):

    state["tasks"][str(task.task_id)] = task

    with pytest.raises(ValueError, match="no successful result"):

        FoundryStateValidator.validate(state)


def test_completion_without_approval(state):

    state["current_stage"] = "completed"
    state["workflow_status"] = "completed"

    with pytest.raises(ValueError, match="Human approval"):

        FoundryStateValidator.validate(state)