from langgraph.graph import END, START, StateGraph

from foundry.core.orchestrator import FoundryOrchestrator
from foundry.graph.orchestrator_nodes import OrchestratorNodes
from foundry.graph.sandbox_execution_node import SandboxExecutionNode
from foundry.graph.state import FoundryState
from foundry.graph.workflow import WorkflowStage
from foundry.sandbox.execution_service import SandboxExecutionService

from langgraph.checkpoint.base import BaseCheckpointSaver


class FoundryWorkflowGraph:
    def __init__(
        self,
        orchestrator: FoundryOrchestrator,
        sandbox_service: SandboxExecutionService,
    ) -> None:
        self.nodes = OrchestratorNodes(orchestrator)
        self._sandbox_node = SandboxExecutionNode(sandbox_service, orchestrator)

    def build(self, *, checkpointer: BaseCheckpointSaver | None = None):    
        graph = StateGraph(FoundryState)

        review_node = (
            self.nodes.checkpointed_human_review
            if checkpointer is not None
            else self.nodes.human_review
        )

        stages = [
            (WorkflowStage.INITIALIZATION.value, self.nodes.initialize),
            (WorkflowStage.ARCHITECTURE.value, self.nodes.run_architecture),
            (
                WorkflowStage.FORMAL_SPECIFICATION.value,
                self.nodes.run_formal_specification,
            ),
            (WorkflowStage.CODING.value, self.nodes.run_coding),
            (WorkflowStage.VERIFICATION.value, self.nodes.run_verification),
            (WorkflowStage.SECURITY_AUDIT.value, self.nodes.run_security_audit),
            ("sandbox_execution", self._sandbox_node.run),
            (WorkflowStage.HUMAN_REVIEW.value, review_node),
        ]
        for name, node in stages:
            graph.add_node(name, node)

        graph.add_edge(START, stages[0][0])

        for (source, _), (target, _) in zip(stages, stages[1:]):
            routes = {"success": target, "failed": END}
            selector = self.nodes.route_execution
            if source in (WorkflowStage.VERIFICATION.value, WorkflowStage.SECURITY_AUDIT.value, 'sandbox_execution'):
                routes["repair"] = WorkflowStage.CODING.value
                selector = self.nodes.route_after_check
            graph.add_conditional_edges(source, selector, routes)

        graph.add_edge(stages[-1][0], END)

        return graph.compile(checkpointer=checkpointer)
