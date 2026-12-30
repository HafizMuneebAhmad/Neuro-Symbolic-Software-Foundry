from foundry.agents.code_artifact_collector import CodeArtifactCollector
from foundry.core.github_check_runs import FoundryCheckRun
from foundry.graph.verification_route import VerificationRouter
from foundry.schemas.agent_task import AgentRole, TaskStatus
from foundry.schemas.github_run import BoundWorkflowRun
from foundry.schemas.verification_report import VerificationReport


class VerificationGateError(ValueError):
    pass


class VerificationStatusGate:
    @staticmethod
    def require_pass(
        run: BoundWorkflowRun,
        check: FoundryCheckRun,
    ) -> VerificationReport:
        state = run.state
        requirement = state.get("requirement")

        if (
            check.binding != run.binding
            or requirement is None
            or requirement.request_id != run.binding.request_id
        ):
            raise VerificationGateError("Verification gate run identity mismatch.")

        current_artifacts = [
            artifact.model_dump(mode="json")
            for artifact in CodeArtifactCollector.collect(state)
        ]
        if not current_artifacts:
            raise VerificationGateError("No current code artifacts.")

        current_tasks = [
            task
            for task in state.get("tasks", {}).values()
            if task.assigned_to == AgentRole.VERIFIER
            and task.input_data.get("code_artifacts") == current_artifacts
        ]
        if len(current_tasks) != 1:
            raise VerificationGateError("Expected one verifier task for current artifacts.")

        task = current_tasks[0]
        if task.status != TaskStatus.COMPLETED:
            raise VerificationGateError("Current verifier task is incomplete.")

        reports = [
            report
            for key, report in state.get("verification_reports", {}).items()
            if key == str(report.report_id) and report.task_id == task.task_id
        ]
        if len(reports) != 1:
            raise VerificationGateError("Expected one synchronized verification report.")

        report = reports[0]
        if (
            VerificationRouter.select(report) != "success"
            or report.properties_checked == 0
            or report.properties_passed != report.properties_checked
        ):
            raise VerificationGateError("Current artifacts did not pass verification.")

        return report