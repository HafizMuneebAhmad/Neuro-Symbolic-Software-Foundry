from pydantic import ValidationError

from foundry.core.github_check_runs import FoundryCheckRun
from foundry.core.verification_status_gate import VerificationStatusGate
from foundry.schemas.agent_result import AgentResultStatus
from foundry.schemas.agent_task import AgentRole, TaskStatus
from foundry.schemas.github_run import BoundWorkflowRun
from foundry.schemas.security_audit_report import SecurityAuditReport, SecurityAuditStatus


class SecurityAuditGateError(ValueError):
    pass


class SecurityAuditStatusGate:
    @staticmethod
    def require_pass(
        run: BoundWorkflowRun,
        check: FoundryCheckRun,
    ) -> SecurityAuditReport:
        proof = VerificationStatusGate.require_pass(run, check)
        state = run.state

        audit_tasks = [
            task
            for task in state.get("tasks", {}).values()
            if task.assigned_to == AgentRole.SECURITY_AUDITOR
            and task.dependencies == [proof.task_id]
        ]
        if len(audit_tasks) != 1:
            raise SecurityAuditGateError("Expected one audit task for the current proof.")

        task = audit_tasks[0]
        if task.status != TaskStatus.COMPLETED:
            raise SecurityAuditGateError("Current security audit task is incomplete.")

        if task.input_data.get("verification_report") != proof.model_dump(mode="json"):
            raise SecurityAuditGateError("Audit task references a different proof.")

        results = [
            result
            for key, result in state.get("agent_results", {}).items()
            if key == str(result.result_id)
            and result.task_id == task.task_id
            and result.agent == AgentRole.SECURITY_AUDITOR
            and result.status == AgentResultStatus.SUCCESS
        ]
        if len(results) != 1:
            raise SecurityAuditGateError("Expected one successful security audit result.")

        payload = results[0].output_data.get("security_audit_report")
        if not isinstance(payload, dict) or not {"report_id", "created_at"} <= payload.keys():
            raise SecurityAuditGateError("Security audit report identity is missing.")

        try:
            report = SecurityAuditReport.model_validate(payload)
        except ValidationError as error:
            raise SecurityAuditGateError("Invalid security audit report.") from error

        if report.task_id != task.task_id or report.verification_report_id != proof.report_id:
            raise SecurityAuditGateError("Security audit report identity mismatch.")

        if report.status != SecurityAuditStatus.PASSED:
            raise SecurityAuditGateError(f"Security audit blocked: {report.report_id}")

        if state.get("current_stage") not in {"human_review", "completed"}:
            raise SecurityAuditGateError("Workflow has not advanced past security audit.")

        return report