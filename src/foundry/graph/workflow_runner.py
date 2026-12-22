from typing import cast

from foundry.core.orchestrator import FoundryOrchestrator
from foundry.graph.workflow_graph import FoundryWorkflowGraph
from foundry.graph.state import FoundryState
from foundry.graph.state_factory import FoundryStateFactory
from foundry.graph.state_validator import FoundryStateValidator
from foundry.schemas.requirements import RequirementInput


class FoundryWorkflowRunner:

    def __init__(self, orchestrator: FoundryOrchestrator):

        self.graph = FoundryWorkflowGraph(orchestrator).build()

    async def run(
        self,
        requirement: RequirementInput
    ) -> FoundryState:

        initial_state = FoundryStateFactory.create_initial_state(
            requirement
        )

        result = await self.graph.ainvoke(initial_state)

        final_state = cast(FoundryState, result)

        FoundryStateValidator.validate(final_state)

        return final_state