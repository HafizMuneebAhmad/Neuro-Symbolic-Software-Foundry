import asyncio
from unittest.mock import Mock, AsyncMock

from foundry.core.orchestrator import FoundryOrchestrator
from foundry.graph.orchestrator_nodes import OrchestratorNodes


def test_formal_specifier_node():

    orchestrator = Mock(spec=FoundryOrchestrator)
    nodes = OrchestratorNodes(orchestrator)

    state = {
        "current_stage": "formal_specification",
        "workflow_status": "running"
    }

    updated_state = {
        **state,
        "current_stage": "coding"
    }

    orchestrator.run_formal_specification = AsyncMock(
        return_value=updated_state
    )

    nodes.calculate_updates = Mock(
        return_value={"current_stage": "coding"}
    )

    updates = asyncio.run(nodes.run_formal_specification(state))

    orchestrator.run_formal_specification.assert_awaited_once_with(state)

    nodes.calculate_updates.assert_called_once_with(
        state,
        updated_state
    )

    assert updates == {"current_stage": "coding"}