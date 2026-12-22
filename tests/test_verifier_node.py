import asyncio
from unittest.mock import Mock, AsyncMock

from foundry.core.orchestrator import FoundryOrchestrator
from foundry.graph.orchestrator_nodes import OrchestratorNodes


def test_verifier_node():

    orchestrator = Mock(spec=FoundryOrchestrator)
    nodes = OrchestratorNodes(orchestrator)

    state = {
        "current_stage": "verification",
        "workflow_status": "running"
    }

    updated_state = {
        **state,
        "current_stage": "security_audit"
    }

    orchestrator.run_verification = AsyncMock(
        return_value=updated_state
    )

    nodes.calculate_updates = Mock(
        return_value={"current_stage": "security_audit"}
    )

    updates = asyncio.run(nodes.run_verification(state))

    orchestrator.run_verification.assert_awaited_once_with(state)

    nodes.calculate_updates.assert_called_once_with(
        state,
        updated_state
    )

    assert updates == {"current_stage": "security_audit"}