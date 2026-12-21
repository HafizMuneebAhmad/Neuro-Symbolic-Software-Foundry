from uuid import UUID

from foundry.agents.security_audit_input_validator import SecurityAuditInputValidator
from foundry.agents.security_audit_report_builder import SecurityAuditReportBuilder
from foundry.agents.security_auditor_task_factory import SecurityAuditorTaskFactory
from foundry.agents.security_scanning_engine import SecurityScanningEngine
from foundry.graph.state import FoundryState
from foundry.graph.state_transaction import StateTransaction
from foundry.graph.state_validator import FoundryStateValidator
from foundry.graph.verification_report_synchronizer import (
    VerificationReportStateSynchronizer,
)
from foundry.graph.workflow import WorkflowStage, WorkflowStatus
from foundry.schemas.agent_result import AgentResultStatus
from foundry.schemas.agent_task import AgentRole, TaskStatus
from foundry.schemas.code_artifact import ModuleCodeArtifact
from foundry.schemas.security_audit_report import SecurityAuditReport


class SecurityAuditReportSynchronizer:
    @classmethod
    def synchronize(
        cls,
        state: FoundryState,
        task_id: UUID,
        engine: SecurityScanningEngine,
    ) -> FoundryState:
        FoundryStateValidator.validate(state)

        if (
            state["current_stage"] != WorkflowStage.SECURITY_AUDIT
            or state["workflow_status"] != WorkflowStatus.RUNNING
        ):
            raise ValueError("A running security audit is required.")

        task = state["tasks"].get(str(task_id))
        if (
            task is None
            or task.assigned_to != AgentRole.SECURITY_AUDITOR
            or task.status != TaskStatus.COMPLETED
        ):
            raise ValueError("Completed security auditor task required.")

        verifier = SecurityAuditorTaskFactory.resolve_verifier_task(state)
        verification = SecurityAuditorTaskFactory.resolve_verification_report(
            state, verifier
        )
        VerificationReportStateSynchronizer.validate_task_payload(state, verifier)

        expected_input = {
            **verifier.input_data,
            "verification_report": verification.model_dump(mode="json"),
        }
        if task.input_data != expected_input:
            raise ValueError("Audit input differs from the verified handoff.")

        inputs = SecurityAuditInputValidator.validate(task)
        results = [
            result
            for result in state["agent_results"].values()
            if result.task_id == task_id
            and result.agent == AgentRole.SECURITY_AUDITOR
            and result.status == AgentResultStatus.SUCCESS
        ]
        if len(results) != 1:
            raise ValueError("Exactly one successful audit result required.")

        result = results[0]
        payload = result.output_data.get("security_audit_report")
        if not isinstance(payload, dict) or not {"report_id", "created_at"} <= payload.keys():
            raise ValueError("Stored audit report is missing its ID or timestamp.")

        report = SecurityAuditReport.model_validate(payload)
        if report.task_id != task_id or report.verification_report_id != verification.report_id:
            raise ValueError("Audit report belongs to a different task or verification.")

        cls.validate_scan(report, inputs.code_artifacts, engine)

        accepted = result.model_copy(
            update={
                "output_data": {
                    **result.output_data,
                    "security_audit_report": report.model_dump(mode="json"),
                }
            },
            deep=True,
        )
        return StateTransaction.apply(
            state,
            {"agent_results": {str(accepted.result_id): accepted}},
        )

    @staticmethod
    def validate_scan(
        report: SecurityAuditReport,
        artifacts: list[ModuleCodeArtifact],
        engine: SecurityScanningEngine,
    ) -> None:
        files_scanned, findings = engine.scan(artifacts)
        if report.files_scanned != files_scanned:
            raise ValueError("Audit file count differs from the verified scan.")

        expected = SecurityAuditReportBuilder.deduplicate(findings)
        if report.findings != expected:
            raise ValueError("Audit findings differ from the verified scan.")