import pytest
from unittest.mock import Mock

from foundry.core.orchestrator import FoundryOrchestrator
from foundry.graph.orchestrator_nodes import OrchestratorNodes


def test_human_review_node():

    nodes = OrchestratorNodes(Mock(spec=FoundryOrchestrator))
    nodes.validate_state = Mock(return_value={})

    state = {
        "current_stage": "human_review",
        "workflow_status": "waiting_for_approval",
        "human_approved": None
    }

    assert nodes.human_review(state) == {}
    assert state["human_approved"] is None

    nodes.validate_state.assert_called_once_with(state)


def test_reject_premature_human_review():

    nodes = OrchestratorNodes(Mock(spec=FoundryOrchestrator))

    state = {
        "current_stage": "security_audit",
        "workflow_status": "running"
    }

    with pytest.raises(ValueError, match="not ready for human review"):
        nodes.human_review(state)