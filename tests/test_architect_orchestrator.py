import asyncio
from unittest.mock import MagicMock, AsyncMock

import pytest

from langchain_core.language_models import BaseChatModel

from foundry.agents.architect_agent import ArchitectAgent
from foundry.agents.registry import AgentRegistry
from foundry.core.orchestrator import FoundryOrchestrator
from foundry.graph.workflow import WorkflowStage, WorkflowStatus
from foundry.schemas.requirements import RequirementInput
from foundry.schemas.architecture import ArchitectureSchema, ModuleSpec
from foundry.schemas.agent_task import AgentRole, TaskStatus
from foundry.schemas.agent_result import AgentResultStatus


@pytest.fixture
def architecture():
    return ArchitectureSchema(
        project_name="Banking System",
        project_description="A modular banking transaction system.",
        modules=[
            ModuleSpec(
                name="accounts",
                purpose="Manage banking accounts and balances.",
                files=["accounts.py"],
                public_interfaces=["AccountManager"]
            ),
            ModuleSpec(
                name="transactions",
                purpose="Process banking transactions securely.",
                files=["transactions.py"],
                dependencies=["accounts"],
                public_interfaces=["TransactionManager"]
            )
        ],
        entrypoints=["transactions"]
    )


@pytest.fixture
def orchestrator(architecture):
    model = MagicMock(spec=BaseChatModel)

    model.with_structured_output.return_value.ainvoke = AsyncMock(
        return_value=architecture
    )

    registry = AgentRegistry()
    registry.register(ArchitectAgent(model))

    return FoundryOrchestrator(registry)


@pytest.fixture
def initial_state(orchestrator):
    requirement = RequirementInput(
        description="Develop a secure banking transaction system.",
        acceptance_criteria=["Prevent negative account balances"]
    )

    return orchestrator.initialize(requirement)


def test_architecture_execution(
    orchestrator,
    initial_state,
    architecture
):
    state = asyncio.run(
        orchestrator.run_architecture(initial_state)
    )

    assert state["architecture"] == architecture
    assert state["workflow_status"] == WorkflowStatus.RUNNING


def test_stage_transition(orchestrator, initial_state):
    state = asyncio.run(
        orchestrator.run_architecture(initial_state)
    )

    assert state["current_stage"] == (
        WorkflowStage.FORMAL_SPECIFICATION
    )


def test_task_completion(orchestrator, initial_state):
    state = asyncio.run(
        orchestrator.run_architecture(initial_state)
    )

    assert len(state["tasks"]) == 1

    task = next(iter(state["tasks"].values()))

    assert task.assigned_to == AgentRole.ARCHITECT
    assert task.status == TaskStatus.COMPLETED


def test_result_persistence(orchestrator, initial_state):
    state = asyncio.run(
        orchestrator.run_architecture(initial_state)
    )

    assert len(state["agent_results"]) == 1

    result = next(iter(state["agent_results"].values()))

    assert result.status == AgentResultStatus.SUCCESS
    assert str(result.task_id) in state["tasks"]

    assert result.output_data["execution_layers"] == [
        ["accounts"],
        ["transactions"]
    ]


def test_state_immutability(orchestrator, initial_state):
    updated = asyncio.run(
        orchestrator.run_architecture(initial_state)
    )

    assert updated is not initial_state
    assert initial_state["architecture"] is None
    assert initial_state["tasks"] == {}
    assert initial_state["agent_results"] == {}
    assert initial_state["current_stage"] == (
        WorkflowStage.ARCHITECTURE
    )


def test_invalid_stage(orchestrator, initial_state):
    initial_state["current_stage"] = WorkflowStage.CODING.value

    with pytest.raises(ValueError, match="Invalid architecture stage"):
        asyncio.run(
            orchestrator.run_architecture(initial_state)
        )


def test_duplicate_execution(orchestrator, initial_state):
    updated = asyncio.run(
        orchestrator.run_architecture(initial_state)
    )

    with pytest.raises(ValueError, match="Invalid architecture stage"):
        asyncio.run(
            orchestrator.run_architecture(updated)
        )