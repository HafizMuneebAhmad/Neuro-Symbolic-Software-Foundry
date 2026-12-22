from langgraph.graph import END, START, StateGraph

from foundry.agents.registry import AgentRegistry
from foundry.core.orchestrator import FoundryOrchestrator
from foundry.graph.orchestrator_nodes import OrchestratorNodes
from foundry.graph.state import FoundryState
from foundry.graph.state_transaction import StateTransaction
from foundry.schemas.agent_task import AgentRole, AgentTask
from foundry.schemas.requirements import RequirementInput


def test_graph_merges_task_delta_and_appends_only_new_errors():
    orchestrator = FoundryOrchestrator(AgentRegistry())
    initial = orchestrator.initialize(
        RequirementInput(
            description="Build an integer addition function.",
            acceptance_criteria=["Return the sum of two integers."],
        )
    )
    first = AgentTask(
        assigned_to=AgentRole.ARCHITECT,
        description="Design the module layout.",
        input_data={},
    )
    second = AgentTask(
        assigned_to=AgentRole.FORMAL_SPECIFIER,
        description="Specify the addition contract.",
        input_data={},
        dependencies=[first.task_id],
    )
    first_id, second_id = str(first.task_id), str(second.task_id)
    initial = StateTransaction.apply(
        initial, {"tasks": {first_id: first}, "errors": ["First timeout"]}
    )

    def record_attempt(state: FoundryState) -> dict:
        delta = {"tasks": {second_id: second}, "errors": ["Second timeout"]}
        current = StateTransaction.apply(state, delta)
        updates = OrchestratorNodes.calculate_updates(state, current)
        assert updates == delta
        return updates

    builder = StateGraph(FoundryState)
    builder.add_node("record_attempt", record_attempt)
    builder.add_edge(START, "record_attempt")
    builder.add_edge("record_attempt", END)

    result = builder.compile().invoke(initial)

    assert result["tasks"] == {first_id: first, second_id: second}
    assert result["errors"] == ["First timeout", "Second timeout"]
    assert initial["tasks"] == {first_id: first}
    assert initial["errors"] == ["First timeout"]