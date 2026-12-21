from uuid import UUID

from foundry.schemas.security_finding import (
    SecurityFinding,
    SecuritySeverity,
)
from foundry.schemas.security_audit_report import SecurityAuditReport


class SecurityAuditReportBuilder:

    SEVERITY_PRIORITY = {
        SecuritySeverity.CRITICAL: 0,
        SecuritySeverity.HIGH: 1,
        SecuritySeverity.MEDIUM: 2,
        SecuritySeverity.LOW: 3,
    }

    @classmethod
    def deduplicate(
        cls,
        findings: list[SecurityFinding],
    ) -> tuple[SecurityFinding, ...]:

        unique = {}

        for finding in findings:
            key = (
                finding.artifact_id,
                finding.file_path,
                finding.line_number,
                finding.rule_id,
                finding.message,
            )

            existing = unique.get(key)

            if (
                existing is None
                or cls.SEVERITY_PRIORITY[finding.severity]
                < cls.SEVERITY_PRIORITY[existing.severity]
            ):
                unique[key] = finding.model_copy(deep=True)

        return tuple(
            sorted(
                unique.values(),
                key=lambda item: (
                    cls.SEVERITY_PRIORITY[item.severity],
                    item.file_path,
                    item.line_number,
                    item.rule_id,
                    item.message,
                    str(item.artifact_id),
                ),
            )
        )

    @classmethod
    def build(
        cls,
        task_id: UUID,
        verification_report_id: UUID,
        files_scanned: int,
        findings: list[SecurityFinding],
    ) -> SecurityAuditReport:

        return SecurityAuditReport(
            task_id=task_id,
            verification_report_id=verification_report_id,
            files_scanned=files_scanned,
            findings=cls.deduplicate(findings),
        )