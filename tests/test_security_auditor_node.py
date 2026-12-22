import asyncio
import pytest
from unittest.mock import Mock, AsyncMock

from foundry.core.orchestrator import FoundryOrchestrator
from foundry.graph.orchestrator_nodes import OrchestratorNodes


@pytest.mark.parametrize("expected_updates", [
    {
        "current_stage": "human_review",
        "workflow_status": "waiting_for_approval"
    },
    {
        "workflow_status": "failed",
        "errors": ["Security audit blocked"]
    }
])
def test_security_auditor_node(expected_updates):

    orchestrator = Mock(spec=FoundryOrchestrator)
    nodes = OrchestratorNodes(orchestrator)

    state = {
        "current_stage": "security_audit",
        "workflow_status": "running"
    }

    updated_state = {
        **state,
        **expected_updates
    }

    orchestrator.run_security_audit = AsyncMock(
        return_value=updated_state
    )

    nodes.calculate_updates = Mock(
        return_value=expected_updates
    )

    updates = asyncio.run(nodes.run_security_audit(state))

    orchestrator.run_security_audit.assert_awaited_once_with(state)

    nodes.calculate_updates.assert_called_once_with(
        state,
        updated_state
    )

    assert updates == expected_updates