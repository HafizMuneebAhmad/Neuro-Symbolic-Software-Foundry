from foundry.graph.state import FoundryState
from foundry.graph.state_manager import FoundryStateManager
from foundry.graph.state_transaction import StateTransaction
from foundry.graph.state_validator import FoundryStateValidator

from foundry.graph.workflow import (
    WorkflowStage,
    WorkflowStatus
)


class FoundryNodes:

    @staticmethod
    def initialize(state: FoundryState) -> dict:

        FoundryStateValidator.validate(state)

        updates = {
            **FoundryStateManager.transition_status(
                state,
                WorkflowStatus.RUNNING
            ),

            **FoundryStateManager.transition_stage(
                state,
                WorkflowStage.ARCHITECTURE
            )
        }

        StateTransaction.apply(state, updates)

        return updates

    @staticmethod
    def validate_state(state: FoundryState) -> dict:

        FoundryStateValidator.validate(state)

        return {}