from langgraph.graph import StateGraph, START, END

from foundry.core.orchestrator import FoundryOrchestrator
from foundry.graph.state import FoundryState
from foundry.graph.orchestrator_nodes import OrchestratorNodes


class FoundryExecutionGraph:

    def __init__(self, orchestrator: FoundryOrchestrator):

        self.nodes = OrchestratorNodes(orchestrator)

    def build(self):

        builder = StateGraph(FoundryState)

        builder.add_node(
            "execute_tasks",
            self.nodes.execute_tasks
        )

        builder.add_node(
            "validate_state",
            self.nodes.validate_state
        )

        builder.add_edge(
            START,
            "execute_tasks"
        )

        builder.add_conditional_edges(
            "execute_tasks",
            self.nodes.route_execution,
            {
                "success": "validate_state",
                "failed": END
            }
        )

        builder.add_edge(
            "validate_state",
            END
        )

        return builder.compile()