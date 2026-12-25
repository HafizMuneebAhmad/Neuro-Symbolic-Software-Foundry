from typing import cast

from foundry.core.orchestrator import FoundryOrchestrator
from foundry.graph.workflow_graph import FoundryWorkflowGraph
from foundry.graph.state import FoundryState
from foundry.graph.state_factory import FoundryStateFactory
from foundry.graph.state_validator import FoundryStateValidator
from foundry.schemas.requirements import RequirementInput
from foundry.sandbox.execution_service import SandboxExecutionService


class FoundryWorkflowRunner:

    def __init__(self, 
                orchestrator: FoundryOrchestrator,
                sandbox_service: SandboxExecutionService) -> None:

        self._repair_budget = orchestrator.repair_policy.max_repair_attempts
        self.graph = FoundryWorkflowGraph(orchestrator=orchestrator,
                                        sandbox_service=sandbox_service).build() 

    async def run(
        self,
        requirement: RequirementInput
    ) -> FoundryState:

        initial_state = FoundryStateFactory.create_initial_state(
            requirement
        )

        # A security repair revisits coding, verification, and audit.
        result = await self.graph.ainvoke(
            initial_state,
            config={"recursion_limit": max(25, 10 + 3 * self._repair_budget)},
        )

        final_state = cast(FoundryState, result)

        FoundryStateValidator.validate(final_state)

        return final_state