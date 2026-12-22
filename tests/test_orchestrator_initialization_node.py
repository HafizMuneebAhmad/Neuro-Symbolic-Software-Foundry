import pytest

from foundry.agents.registry import AgentRegistry
from foundry.core.orchestrator import FoundryOrchestrator
from foundry.graph.orchestrator_nodes import OrchestratorNodes
from foundry.graph.state_factory import FoundryStateFactory
from foundry.schemas.requirements import RequirementInput


def test_initialize_node():

    orchestrator = FoundryOrchestrator(AgentRegistry())
    nodes = OrchestratorNodes(orchestrator)

    requirement = RequirementInput(
        description="Build an integer addition function.",
        acceptance_criteria=["Return correct sum"]
    )

    state = FoundryStateFactory.create_initial_state(requirement)

    updates = nodes.initialize(state)

    assert updates == {
        "current_stage": "architecture",
        "workflow_status": "running"
    }

    assert state["current_stage"] == "initialization"
    assert state["workflow_status"] == "initialized"


def test_prevent_workflow_reinitialization():

    orchestrator = FoundryOrchestrator(AgentRegistry())
    nodes = OrchestratorNodes(orchestrator)

    requirement = RequirementInput(
        description="Build an integer addition function.",
        acceptance_criteria=["Return correct sum"]
    )

    state = orchestrator.initialize(requirement)

    with pytest.raises(ValueError, match="initialization state"):
        nodes.initialize(state)