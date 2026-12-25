from foundry.schemas.repair_loop import RepairFeedback
from foundry.schemas.security_audit_report import SecurityAuditReport
from foundry.schemas.security_finding import SecuritySeverity


class SecurityFindingFeedbackBuilder:
    @staticmethod
    def build(report: SecurityAuditReport) -> list[RepairFeedback]:
        feedback: list[RepairFeedback] = []

        for finding in report.findings:
            severity = SecuritySeverity(finding.severity)
            if severity not in (SecuritySeverity.HIGH, SecuritySeverity.CRITICAL):
                continue

            feedback.append(
                RepairFeedback(
                    source="security_audit",
                    source_task_id=report.task_id,
                    artifact_id=finding.artifact_id,
                    file_path=finding.file_path,
                    check_name=finding.rule_id,
                    message=f"[{severity.value}] line {finding.line_number}: {finding.message}",
                )
            )

        return feedback