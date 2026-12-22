import asyncio
from unittest.mock import Mock, AsyncMock

from foundry.core.orchestrator import FoundryOrchestrator
from foundry.graph.orchestrator_nodes import OrchestratorNodes


def test_coder_node():

    orchestrator = Mock(spec=FoundryOrchestrator)
    nodes = OrchestratorNodes(orchestrator)

    state = {
        "current_stage": "coding",
        "workflow_status": "running"
    }

    updated_state = {
        **state,
        "current_stage": "verification"
    }

    orchestrator.run_coding = AsyncMock(
        return_value=updated_state
    )

    nodes.calculate_updates = Mock(
        return_value={"current_stage": "verification"}
    )

    updates = asyncio.run(nodes.run_coding(state))

    orchestrator.run_coding.assert_awaited_once_with(state)

    nodes.calculate_updates.assert_called_once_with(
        state,
        updated_state
    )

    assert updates == {"current_stage": "verification"}