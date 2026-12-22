import asyncio
from unittest.mock import Mock, AsyncMock, patch

from foundry.agents.registry import AgentRegistry
from foundry.core.orchestrator import FoundryOrchestrator
from foundry.graph.state_factory import FoundryStateFactory
from foundry.graph.workflow_runner import FoundryWorkflowRunner
from foundry.schemas.requirements import RequirementInput


def test_async_workflow_runner():

    orchestrator = FoundryOrchestrator(AgentRegistry())

    requirement = RequirementInput(
        description="Build an integer addition function.",
        acceptance_criteria=["Return correct sum"]
    )

    initial_state = FoundryStateFactory.create_initial_state(
        requirement
    )

    expected_state = orchestrator.fail_workflow(
        orchestrator.initialize(requirement),
        "Architecture generation failed"
    )

    graph = Mock()
    graph.ainvoke = AsyncMock(return_value=expected_state)

    with patch(
        "foundry.graph.workflow_runner.FoundryWorkflowGraph.build",
        return_value=graph
    ):
        runner = FoundryWorkflowRunner(orchestrator)

    result = asyncio.run(runner.run(requirement))

    graph.ainvoke.assert_awaited_once_with(initial_state)

    assert result == expected_state
    assert result["workflow_status"] == "failed"