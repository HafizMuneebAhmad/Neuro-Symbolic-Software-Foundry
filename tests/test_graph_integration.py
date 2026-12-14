import pytest

from langgraph.graph import StateGraph, START, END

from foundry.graph.builder import FoundryGraphBuilder
from foundry.graph.state import FoundryState
from foundry.graph.state_factory import FoundryStateFactory
from foundry.graph.state_validator import FoundryStateValidator

from foundry.schemas.requirements import RequirementInput
from foundry.schemas.agent_task import AgentTask, AgentRole


@pytest.fixture
def state():

    return FoundryStateFactory.create_initial_state(
        RequirementInput(
            description="Build a secure authentication system",
            acceptance_criteria=[
                "Users must authenticate securely"
            ]
        )
    )


@pytest.fixture
def graph():

    return FoundryGraphBuilder().build()

def test_graph_compilation(graph):

    assert graph is not None
    assert callable(graph.invoke)


def test_graph_execution(graph, state):

    result = graph.invoke(state)

    assert result["current_stage"] == "architecture"
    assert result["workflow_status"] == "running"


def test_requirement_preserved(graph, state):

    result = graph.invoke(state)

    assert result["requirement"] == state["requirement"]


def test_original_state_unchanged(graph, state):

    graph.invoke(state)

    assert state["current_stage"] == "initialization"
    assert state["workflow_status"] == "initialized"


def test_final_state_integrity(graph, state):

    result = graph.invoke(state)

    FoundryStateValidator.validate(result)


def test_invalid_initial_state_rejected(graph, state):

    state["retry_count"] = -1

    with pytest.raises(ValueError):

        graph.invoke(state)
        
def test_parallel_task_reducer(state):

    architect_task = AgentTask(
        assigned_to=AgentRole.ARCHITECT,
        description="Design software architecture",
        input_data={}
    )

    coder_task = AgentTask(
        assigned_to=AgentRole.CODER,
        description="Implement software modules",
        input_data={}
    )

    def architect_node(state: FoundryState):

        return {
            "tasks": {
                str(architect_task.task_id): architect_task
            }
        }

    def coder_node(state: FoundryState):

        return {
            "tasks": {
                str(coder_task.task_id): coder_task
            }
        }

    builder = StateGraph(FoundryState)

    builder.add_node("architect", architect_node)
    builder.add_node("coder", coder_node)

    builder.add_edge(START, "architect")
    builder.add_edge(START, "coder")

    builder.add_edge("architect", END)
    builder.add_edge("coder", END)

    graph = builder.compile()

    result = graph.invoke(state)

    assert len(result["tasks"]) == 2

    assert str(architect_task.task_id) in result["tasks"]
    assert str(coder_task.task_id) in result["tasks"]


def test_parallel_error_reducer(state):

    builder = StateGraph(FoundryState)

    builder.add_node(
        "node_a",
        lambda state: {"errors": ["Error A"]}
    )

    builder.add_node(
        "node_b",
        lambda state: {"errors": ["Error B"]}
    )

    builder.add_edge(START, "node_a")
    builder.add_edge(START, "node_b")

    builder.add_edge("node_a", END)
    builder.add_edge("node_b", END)

    graph = builder.compile()

    result = graph.invoke(state)

    assert sorted(result["errors"]) == [
        "Error A",
        "Error B"
    ]
            