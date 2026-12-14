from foundry.core.orchestrator import FoundryOrchestrator

from foundry.graph.state import FoundryState
from foundry.graph.workflow import WorkflowStatus
from foundry.graph.state_validator import FoundryStateValidator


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