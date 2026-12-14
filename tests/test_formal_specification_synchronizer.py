from uuid import uuid4

import pytest

from foundry.graph.formal_specification_synchronizer import (
    FormalSpecificationStateSynchronizer
)
from foundry.graph.state_factory import FoundryStateFactory
from foundry.graph.workflow import WorkflowStage, WorkflowStatus
from foundry.agents.architect_task_factory import ArchitectTaskFactory
from foundry.agents.formal_specifier_task_factory import (
    FormalSpecifierTaskFactory
)
from foundry.schemas.agent_task import AgentRole, TaskStatus
from foundry.schemas.agent_result import AgentResult, AgentResultStatus
from foundry.schemas.requirements import RequirementInput
from foundry.schemas.architecture import ArchitectureSchema, ModuleSpec
from foundry.schemas.formal_specification import (
    FormalSpecification,
    FormalConstraint,
    ConstraintType
)


@pytest.fixture
def context():
    requirement = RequirementInput(
        description="Develop a secure banking transaction system.",
        acceptance_criteria=["Prevent negative account balances"]
    )

    architecture = ArchitectureSchema(
        project_name="Banking System",
        project_description="A secure banking transaction platform.",
        modules=[
            ModuleSpec(
                name="accounts",
                purpose="Manage customer accounts and balances.",
                files=["accounts.py"],
                public_interfaces=["AccountManager"]
            )
        ],
        entrypoints=["accounts"]
    )

    architect_task = ArchitectTaskFactory.create(requirement)
    architect_task.status = TaskStatus.COMPLETED

    architect_result = AgentResult(
        task_id=architect_task.task_id,
        agent=AgentRole.ARCHITECT,
        status=AgentResultStatus.SUCCESS,
        output_data={
            "architecture": architecture.model_dump(mode="json"),
            "execution_layers": [["accounts"]]
        },
        execution_time_ms=100
    )

    task = FormalSpecifierTaskFactory.create(
        requirement,
        architecture,
        architect_task
    )

    task.status = TaskStatus.COMPLETED

    specification = FormalSpecification(
        task_id=task.task_id,
        constraints=[
            FormalConstraint(
                constraint_id="INV-001",
                description="Account balance must remain non-negative.",
                expression="(>= balance 0)",
                constraint_type=ConstraintType.INVARIANT,
                variables=["balance"]
            )
        ]
    )

    result = AgentResult(
        task_id=task.task_id,
        agent=AgentRole.FORMAL_SPECIFIER,
        status=AgentResultStatus.SUCCESS,
        output_data={
            "formal_specification": specification.model_dump(mode="json"),
            "constraint_consistency": {"INV-001": "sat"}
        },
        execution_time_ms=150
    )

    state = FoundryStateFactory.create_initial_state(requirement)

    state["architecture"] = architecture
    state["current_stage"] = WorkflowStage.FORMAL_SPECIFICATION.value
    state["workflow_status"] = WorkflowStatus.RUNNING.value

    state["tasks"] = {
        str(architect_task.task_id): architect_task,
        str(task.task_id): task
    }

    state["agent_results"] = {
        str(architect_result.result_id): architect_result,
        str(result.result_id): result
    }

    return state, task, result, specification


def test_synchronization(context):
    state, task, _, specification = context

    updated = FormalSpecificationStateSynchronizer.synchronize(
        state,
        task.task_id
    )

    assert updated["formal_specification"] == specification
    assert state["formal_specification"] is None
    assert updated is not state


def test_incomplete_task(context):
    state, task, _, _ = context

    task.status = TaskStatus.RUNNING

    with pytest.raises(ValueError, match="not completed"):
        FormalSpecificationStateSynchronizer.synchronize(
            state,
            task.task_id
        )


def test_invalid_dependency(context):
    state, task, _, _ = context

    task.dependencies = [uuid4()]

    with pytest.raises(ValueError, match="Invalid architect dependency"):
        FormalSpecificationStateSynchronizer.synchronize(
            state,
            task.task_id
        )


def test_architecture_mismatch(context):
    state, task, _, _ = context

    task.input_data["architecture"]["project_name"] = "Another Project"

    with pytest.raises(ValueError, match="Architecture mismatch"):
        FormalSpecificationStateSynchronizer.synchronize(
            state,
            task.task_id
        )


def test_specification_task_id_mismatch(context):
    state, task, result, _ = context

    result.output_data["formal_specification"]["task_id"] = str(uuid4())

    with pytest.raises(ValueError, match="Specification task ID mismatch"):
        FormalSpecificationStateSynchronizer.synchronize(
            state,
            task.task_id
        )


def test_consistency_mismatch(context):
    state, task, result, _ = context

    result.output_data["constraint_consistency"] = {
        "INV-001": "unsat"
    }

    with pytest.raises(ValueError, match="Constraint consistency mismatch"):
        FormalSpecificationStateSynchronizer.synchronize(
            state,
            task.task_id
        )


def test_invalid_workflow_stage(context):
    state, task, _, _ = context

    state["current_stage"] = WorkflowStage.CODING.value

    with pytest.raises(ValueError, match="Invalid workflow stage"):
        FormalSpecificationStateSynchronizer.synchronize(
            state,
            task.task_id
        )