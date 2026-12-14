from uuid import uuid4

import pytest

from foundry.graph.architecture_synchronizer import (
    ArchitectureStateSynchronizer
)
from foundry.graph.state_factory import FoundryStateFactory
from foundry.graph.workflow import WorkflowStage, WorkflowStatus
from foundry.agents.architect_task_factory import ArchitectTaskFactory
from foundry.schemas.agent_task import AgentRole, TaskStatus
from foundry.schemas.agent_result import AgentResult, AgentResultStatus
from foundry.schemas.requirements import RequirementInput
from foundry.schemas.architecture import ArchitectureSchema, ModuleSpec


@pytest.fixture
def prepared_state():
    requirement = RequirementInput(
        description="Develop an inventory management application.",
        acceptance_criteria=["Prevent negative inventory quantities"]
    )

    architecture = ArchitectureSchema(
        project_name="Inventory System",
        project_description="A modular inventory management application.",
        modules=[
            ModuleSpec(
                name="inventory",
                purpose="Manage inventory stock quantities.",
                files=["inventory.py"],
                public_interfaces=["InventoryManager"]
            )
        ],
        entrypoints=["inventory"]
    )

    task = ArchitectTaskFactory.create(requirement)

    task.status = TaskStatus.COMPLETED

    result = AgentResult(
        task_id=task.task_id,
        agent=AgentRole.ARCHITECT,
        status=AgentResultStatus.SUCCESS,
        output_data={
            "architecture": architecture.model_dump(mode="json"),
            "execution_layers": [["inventory"]]
        },
        execution_time_ms=100
    )

    state = FoundryStateFactory.create_initial_state(requirement)

    state["current_stage"] = WorkflowStage.ARCHITECTURE.value
    state["workflow_status"] = WorkflowStatus.RUNNING.value
    state["tasks"][str(task.task_id)] = task
    state["agent_results"][str(result.result_id)] = result

    return state, task, architecture


def test_architecture_synchronization(prepared_state):
    state, task, architecture = prepared_state

    updated = ArchitectureStateSynchronizer.synchronize(
        state,
        task.task_id
    )

    assert updated["architecture"] == architecture
    assert updated["current_stage"] == WorkflowStage.ARCHITECTURE


def test_state_immutability(prepared_state):
    state, task, architecture = prepared_state

    updated = ArchitectureStateSynchronizer.synchronize(
        state,
        task.task_id
    )

    assert updated is not state
    assert state["architecture"] is None
    assert updated["architecture"] == architecture


def test_missing_task(prepared_state):
    state, _, _ = prepared_state

    with pytest.raises(KeyError, match="Task not found"):
        ArchitectureStateSynchronizer.synchronize(
            state,
            uuid4()
        )


def test_incomplete_task(prepared_state):
    state, task, _ = prepared_state

    task.status = TaskStatus.RUNNING

    with pytest.raises(ValueError, match="not completed"):
        ArchitectureStateSynchronizer.synchronize(
            state,
            task.task_id
        )


def test_missing_successful_result(prepared_state):
    state, task, _ = prepared_state

    state["agent_results"] = {}

    with pytest.raises(ValueError, match="successful architect result"):
        ArchitectureStateSynchronizer.synchronize(
            state,
            task.task_id
        )


def test_invalid_workflow_stage(prepared_state):
    state, task, _ = prepared_state

    state["current_stage"] = WorkflowStage.CODING.value

    with pytest.raises(ValueError, match="Invalid workflow stage"):
        ArchitectureStateSynchronizer.synchronize(
            state,
            task.task_id
        )


def test_requirement_mismatch(prepared_state):
    state, task, _ = prepared_state

    task.input_data["requirement"]["description"] = (
        "Develop a completely different application."
    )

    with pytest.raises(ValueError, match="Requirement mismatch"):
        ArchitectureStateSynchronizer.synchronize(
            state,
            task.task_id
        )