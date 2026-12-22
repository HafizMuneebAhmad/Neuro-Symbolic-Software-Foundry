import asyncio
from unittest.mock import AsyncMock

from foundry.agents.registry import AgentRegistry
from foundry.core.orchestrator import FoundryOrchestrator
from foundry.graph.orchestrator_nodes import OrchestratorNodes
from foundry.schemas.requirements import RequirementInput


def test_architect_node():

    orchestrator = FoundryOrchestrator(AgentRegistry())
    nodes = OrchestratorNodes(orchestrator)

    state = orchestrator.initialize(
        RequirementInput(
            description="Build an integer addition function.",
            acceptance_criteria=["Return correct sum"]
        )
    )

    updated_state = orchestrator.fail_workflow(
        state,
        "Architecture generation failed"
    )

    orchestrator.run_architecture = AsyncMock(
        return_value=updated_state
    )

    updates = asyncio.run(nodes.run_architecture(state))

    orchestrator.run_architecture.assert_awaited_once_with(state)

    assert updates == {
        "workflow_status": "failed",
        "errors": ["Architecture generation failed"]
    }

    assert state["workflow_status"] == "running"
    assert state["errors"] == []