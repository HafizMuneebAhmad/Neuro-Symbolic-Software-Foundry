from langgraph.graph import START, END

from foundry.agents.registry import AgentRegistry
from foundry.core.orchestrator import FoundryOrchestrator
from foundry.graph.workflow_graph import FoundryWorkflowGraph


def test_workflow_graph_structure():

    orchestrator = FoundryOrchestrator(AgentRegistry())

    graph = FoundryWorkflowGraph(orchestrator).build()
    structure = graph.get_graph()

    stages = [
        "initialization",
        "architecture",
        "formal_specification",
        "coding",
        "verification",
        "security_audit",
        "human_review"
    ]

    assert set(structure.nodes) == {START, *stages, END}

    edges = {
        (edge.source, edge.target)
        for edge in structure.edges
    }

    assert (START, stages[0]) in edges

    for source, target in zip(stages, stages[1:]):

        assert (source, target) in edges
        assert (source, END) in edges

    assert ("human_review", END) in edges