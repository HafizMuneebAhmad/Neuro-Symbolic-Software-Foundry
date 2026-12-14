from langgraph.graph import StateGraph, START, END

from foundry.graph.state import FoundryState
from foundry.graph.nodes import FoundryNodes


class FoundryGraphBuilder:

    def __init__(self):

        self.builder = StateGraph(FoundryState)

    def register_nodes(self) -> None:

        self.builder.add_node(
            "initialize",
            FoundryNodes.initialize
        )

        self.builder.add_node(
            "validate_state",
            FoundryNodes.validate_state
        )

    def register_edges(self) -> None:

        self.builder.add_edge(
            START,
            "initialize"
        )

        self.builder.add_edge(
            "initialize",
            "validate_state"
        )

        self.builder.add_edge(
            "validate_state",
            END
        )

    def build(self):

        self.register_nodes()
        self.register_edges()

        return self.builder.compile()
    