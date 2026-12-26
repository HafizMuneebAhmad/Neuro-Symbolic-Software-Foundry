from foundry.core.orchestrator import FoundryOrchestrator

from foundry.graph.state import FoundryState
from foundry.graph.workflow import WorkflowStatus, WorkflowStage
from foundry.graph.state_validator import FoundryStateValidator

from langgraph.types import interrupt

from foundry.graph.state_transaction import StateTransaction
from foundry.graph.workflow import StateTransitionManager


class OrchestratorNodes:

    def __init__(self, orchestrator: FoundryOrchestrator):

        self.orchestrator = orchestrator

    @staticmethod
    def calculate_updates(
        previous: FoundryState,
        current: FoundryState
    ) -> dict:

        updates = {}

        record_fields = {
            "tasks",
            "agent_results",
            "verification_reports"
        }

        for field, value in current.items():

            if field in record_fields:

                old_records = previous.get(field, {})

                changed_records = {
                    key: record
                    for key, record in value.items()
                    if key not in old_records
                    or old_records[key] != record
                }

                if changed_records:
                    updates[field] = changed_records

            elif field == "errors":

                new_errors = value[
                    len(previous.get("errors", [])):
                ]

                if new_errors:
                    updates[field] = new_errors

            elif previous.get(field) != value:

                updates[field] = value

        return updates

    async def execute_tasks(
        self,
        state: FoundryState
    ) -> dict:

        updated = await self.orchestrator.run_tasks(state)

        return self.calculate_updates(state, updated)

    @staticmethod
    def validate_state(state: FoundryState) -> dict:

        FoundryStateValidator.validate(state)

        return {}

    @staticmethod
    def route_execution(state: FoundryState) -> str:

        if state["workflow_status"] == WorkflowStatus.FAILED:
            return "failed"

        return "success"
    
    @classmethod
    def route_after_check(cls, state: FoundryState) -> str:
        if cls.route_execution(state) == "failed":
            return "failed"
        if state["current_stage"] == WorkflowStage.CODING:
            return "repair"
        return "success"

    def initialize(self, state: FoundryState) -> dict:

        FoundryStateValidator.validate(state)

        if (
            state["current_stage"] != WorkflowStage.INITIALIZATION.value
            or state["workflow_status"] != WorkflowStatus.INITIALIZED.value
        ):
            raise ValueError("Workflow is not in initialization state")

        updated_state = self.orchestrator.initialize(
            state["requirement"]
        )

        return self.calculate_updates(state, updated_state)
    
    async def run_architecture(self, state: FoundryState) -> dict:

        updated_state = await self.orchestrator.run_architecture(state)

        return self.calculate_updates(state, updated_state)
    
    async def run_formal_specification(
        self,
        state: FoundryState
    ) -> dict:

        updated_state = await self.orchestrator.run_formal_specification(state)

        return self.calculate_updates(state, updated_state)
    
    async def run_coding(self, state: FoundryState) -> dict:

        updated_state = await self.orchestrator.run_coding(state)

        return self.calculate_updates(state, updated_state)
    
    async def run_verification(self, state: FoundryState) -> dict:

        updated_state = await self.orchestrator.run_verification(state)

        return self.calculate_updates(state, updated_state)
    
    async def run_security_audit(self, state: FoundryState) -> dict:

        updated_state = await self.orchestrator.run_security_audit(state)

        return self.calculate_updates(state, updated_state)
    
    def human_review(self, state: FoundryState) -> dict:

        if (
            state["current_stage"] != WorkflowStage.HUMAN_REVIEW.value
            or state["workflow_status"] != WorkflowStatus.WAITING_FOR_APPROVAL.value
        ):
            raise ValueError("Workflow is not ready for human review")

        self.validate_state(state)

        return {}
    
    def checkpointed_human_review(self, state: FoundryState) -> dict:
        self.human_review(state)

        approved = interrupt(
            {
                "kind": "human_review",
                "request_id": str(state["requirement"].request_id),
            }
        )

        if type(approved) is not bool:
            raise ValueError("Human review decision must be True or False")

        if not approved:
            StateTransitionManager.validate_status_transition(
                WorkflowStatus.WAITING_FOR_APPROVAL,
                WorkflowStatus.FAILED,
            )
            updates = {
                "human_approved": False,
                "workflow_status": WorkflowStatus.FAILED.value,
                "errors": ["Human review rejected the build."],
            }
        else:
            StateTransitionManager.validate_status_transition(
                WorkflowStatus.WAITING_FOR_APPROVAL,
                WorkflowStatus.RUNNING,
            )
            StateTransitionManager.validate_stage_transition(
                WorkflowStage.HUMAN_REVIEW,
                WorkflowStage.COMPLETED,
            )
            StateTransitionManager.validate_status_transition(
                WorkflowStatus.RUNNING,
                WorkflowStatus.COMPLETED,
            )
            updates = {
                "human_approved": True,
                "current_stage": WorkflowStage.COMPLETED.value,
                "workflow_status": WorkflowStatus.COMPLETED.value,
            }

        updated = StateTransaction.apply(state, updates)
        return self.calculate_updates(state, updated)
    
    