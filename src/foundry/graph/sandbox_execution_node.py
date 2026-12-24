from asyncio import to_thread
from uuid import uuid4

from foundry.agents.code_artifact_collector import CodeArtifactCollector
from foundry.graph.sandbox_report_synchronizer import SandboxReportSynchronizer
from foundry.graph.state import FoundryState
from foundry.graph.state_transaction import StateTransactionError
from foundry.sandbox.execution_service import SandboxExecutionService
from foundry.schemas.sandbox_execution import SandboxExecutionRequest


class SandboxExecutionNode:
    def __init__(self, service: SandboxExecutionService) -> None:
        self._service = service

    async def run(self, state: FoundryState) -> FoundryState:
        if (
            state.get("current_stage") != "human_review"
            or state.get("workflow_status") != "waiting_for_approval"
        ):
            raise ValueError("Sandbox execution requires a passed security audit")

        task_id = uuid4()

        try:
            artifacts = CodeArtifactCollector.collect(state)
            request = SandboxExecutionRequest(
                task_id=task_id,
                artifacts=artifacts,
            )

            report = await to_thread(
                self._service.run,
                request,
                expected_task_id=task_id,
                expected_artifacts=artifacts,
            )

            synchronized = SandboxReportSynchronizer.synchronize(
                state,
                report,
                expected_task_id=task_id,
            )
        except (OSError, ValueError, StateTransactionError) as exc:
            return {
                "workflow_status": "failed",
                "errors": [f"Sandbox execution rejected: {type(exc).__name__}"],
            }

        key = str(task_id)
        accepted_report = synchronized["sandbox_reports"][key]
        updates: FoundryState = {"sandbox_reports": {key: accepted_report}}

        if accepted_report.status != "passed":
            updates["workflow_status"] = "failed"
            updates["errors"] = [f"Sandbox checks {accepted_report.status}"]

        return updates