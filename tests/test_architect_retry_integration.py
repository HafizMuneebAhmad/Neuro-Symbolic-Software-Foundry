import asyncio
from unittest.mock import MagicMock, AsyncMock

import pytest

from langchain_core.language_models import BaseChatModel

from foundry.agents.architect_agent import ArchitectAgent
from foundry.agents.registry import AgentRegistry
from foundry.core.orchestrator import FoundryOrchestrator
from foundry.core.config import OrchestratorConfig, ExecutionPolicy
from foundry.graph.workflow import WorkflowStage, WorkflowStatus
from foundry.schemas.agent_task import AgentRole, TaskStatus
from foundry.schemas.agent_result import AgentResultStatus
from foundry.schemas.requirements import RequirementInput
from foundry.schemas.architecture import ArchitectureSchema, ModuleSpec


@pytest.fixture
def requirement():
    return RequirementInput(
        description="Develop a secure inventory management system.",
        acceptance_criteria=["Prevent negative stock quantities"]
    )


@pytest.fixture
def architecture():
    return ArchitectureSchema(
        project_name="Inventory System",
        project_description="A secure modular inventory management system.",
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


def create_orchestrator(
    side_effect,
    max_retries: int = 2,
    timeout: float = 5
):
    model = MagicMock(spec=BaseChatModel)

    invoke = AsyncMock(side_effect=side_effect)

    model.with_structured_output.return_value.ainvoke = invoke

    registry = AgentRegistry()
    registry.register(ArchitectAgent(model))

    config = OrchestratorConfig(
        agent_policies={
            AgentRole.ARCHITECT: ExecutionPolicy(
                max_retries=max_retries,
                timeout_seconds=timeout,
                retry_delay_seconds=0
            )
        }
    )

    return FoundryOrchestrator(registry, config), invoke


def test_transient_failure_recovery(requirement, architecture):
    orchestrator, invoke = create_orchestrator([
        RuntimeError("Temporary LLM failure"),
        architecture
    ])

    state = asyncio.run(
        orchestrator.run_architecture(
            orchestrator.initialize(requirement)
        )
    )

    task = next(iter(state["tasks"].values()))

    assert invoke.await_count == 2
    assert task.retry_count == 1
    assert task.status == TaskStatus.COMPLETED
    assert state["architecture"] == architecture
    assert state["current_stage"] == WorkflowStage.FORMAL_SPECIFICATION


def test_invalid_output_recovery(requirement, architecture):
    orchestrator, invoke = create_orchestrator([
        {"project_name": "Invalid"},
        architecture
    ])

    state = asyncio.run(
        orchestrator.run_architecture(
            orchestrator.initialize(requirement)
        )
    )

    results = list(state["agent_results"].values())

    assert invoke.await_count == 2

    assert sum(
        result.status == AgentResultStatus.FAILURE
        for result in results
    ) == 1

    assert sum(
        result.status == AgentResultStatus.SUCCESS
        for result in results
    ) == 1

    assert state["architecture"] == architecture


def test_retry_exhaustion(requirement):
    orchestrator, invoke = create_orchestrator(
        RuntimeError("Persistent LLM failure")
    )

    state = asyncio.run(
        orchestrator.run_architecture(
            orchestrator.initialize(requirement)
        )
    )

    task = next(iter(state["tasks"].values()))

    assert invoke.await_count == 3
    assert task.retry_count == 2
    assert task.status == TaskStatus.FAILED
    assert state["workflow_status"] == WorkflowStatus.FAILED
    assert state["current_stage"] == WorkflowStage.ARCHITECTURE
    assert state["architecture"] is None
    assert len(state["agent_results"]) == 3

    assert all(
        result.status == AgentResultStatus.FAILURE
        for result in state["agent_results"].values()
    )


def test_execution_timeout(requirement):

    async def slow_response(*args, **kwargs):
        await asyncio.sleep(10)

    orchestrator, invoke = create_orchestrator(
        side_effect=slow_response,
        max_retries=0,
        timeout=0.01
    )

    state = asyncio.run(
        orchestrator.run_architecture(
            orchestrator.initialize(requirement)
        )
    )

    result = next(iter(state["agent_results"].values()))

    assert invoke.await_count == 1
    assert result.status == AgentResultStatus.FAILURE
    assert result.error_message == "Agent execution timed out"
    assert state["workflow_status"] == WorkflowStatus.FAILED
    assert state["architecture"] is None