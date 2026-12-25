from uuid import uuid4

import pytest

from foundry.core.security_finding_feedback_builder import SecurityFindingFeedbackBuilder
from foundry.schemas.repair_loop import RepairFeedback
from foundry.schemas.security_audit_report import SecurityAuditReport
from foundry.schemas.security_finding import SecurityFinding, SecuritySeverity


def make_finding(severity: SecuritySeverity, line: int) -> SecurityFinding:
    return SecurityFinding(
        artifact_id=uuid4(),
        file_path=f"src/module_{line}.py",
        line_number=line,
        rule_id="unsafe_call",
        severity=severity,
        message="Replace the unsafe call.",
    )


def make_report(*findings: SecurityFinding) -> SecurityAuditReport:
    return SecurityAuditReport(
        task_id=uuid4(),
        verification_report_id=uuid4(),
        files_scanned=max(1, len({finding.file_path for finding in findings})),
        findings=findings,
    )


def test_mixed_report_preserves_each_blocking_findings_location_and_identity():
    high = make_finding(SecuritySeverity.HIGH, 8)
    medium = make_finding(SecuritySeverity.MEDIUM, 15)
    critical = make_finding(SecuritySeverity.CRITICAL, 23)
    report = make_report(high, medium, critical)

    feedback = SecurityFindingFeedbackBuilder.build(report)

    assert feedback == [
        RepairFeedback(
            source="security_audit",
            source_task_id=report.task_id,
            artifact_id=finding.artifact_id,
            file_path=finding.file_path,
            check_name="unsafe_call",
            message=message,
        )
        for finding, message in (
            (high, "[high] line 8: Replace the unsafe call."),
            (critical, "[critical] line 23: Replace the unsafe call."),
        )
    ]


@pytest.mark.parametrize("severities", [(), (SecuritySeverity.LOW, SecuritySeverity.MEDIUM)])
def test_passed_report_produces_no_repair_feedback(severities):
    report = make_report(
        *(make_finding(severity, line) for line, severity in enumerate(severities, start=1))
    )

    assert SecurityFindingFeedbackBuilder.build(report) == []