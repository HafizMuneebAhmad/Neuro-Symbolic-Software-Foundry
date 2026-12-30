from asyncio import to_thread
from uuid import uuid4

from foundry.agents.code_artifact_collector import CodeArtifactCollector
from foundry.graph.sandbox_report_synchronizer import SandboxReportSynchronizer
from foundry.graph.state import FoundryState
from foundry.graph.state_transaction import StateTransactionError
from foundry.sandbox.execution_service import SandboxExecutionService
from foundry.schemas.sandbox_execution import SandboxExecutionRequest
from foundry.core.infrastructure_errors import InfrastructureUnavailable, is_infrastructure_error


class SandboxExecutionNode:
    def __init__(self, service: SandboxExecutionService, orchestrator=None) -> None:
        self._service = service
        self._orchestrator = orchestrator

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
        except Exception as exc:
            if isinstance(exc, OSError) or is_infrastructure_error(exc):
                raise InfrastructureUnavailable('Sandbox infrastructure is unavailable. Resume from the saved checkpoint.') from None
            if not isinstance(exc, (ValueError, StateTransactionError)):
                raise
            return {
                "workflow_status": "failed",
                "errors": [f"Sandbox execution rejected: {type(exc).__name__}"],
            }

        key = str(task_id)
        accepted_report = synchronized["sandbox_reports"][key]
        if accepted_report.status == 'error':
            raise InfrastructureUnavailable('Sandbox infrastructure reported an execution error. Resume from the saved checkpoint.')
        updates: FoundryState = {"sandbox_reports": {key: accepted_report}}

        if accepted_report.status == 'failed' and self._orchestrator is not None:
            from foundry.core.sandbox_failure_feedback_builder import SandboxFailureFeedbackBuilder
            from foundry.graph.orchestrator_nodes import OrchestratorNodes
            from foundry.graph.state_transaction import StateTransaction
            from foundry.graph.workflow import WorkflowStatus
            feedback = []
            for item in SandboxFailureFeedbackBuilder.build(accepted_report):
                matches = [(artifact, file) for artifact in artifacts for file in artifact.files if file.file_path in item.message]
                if not matches and len(artifacts) == 1:
                    matches = [(artifacts[0], artifacts[0].files[0])]
                for artifact, file in matches:
                    feedback.append(item.model_copy(update={'file_path':file.file_path, 'artifact_id':artifact.artifact_id}))
            if feedback:
                running = StateTransaction.apply(synchronized, self._orchestrator.state_manager.transition_status(synchronized, WorkflowStatus.RUNNING))
                queued = self._orchestrator.queue_repair(running, feedback)
                return OrchestratorNodes.calculate_updates(state, queued)

        if accepted_report.status != "passed":
            updates["workflow_status"] = "failed"
            updates["errors"] = [f"Sandbox checks {accepted_report.status}"]

        return updates
