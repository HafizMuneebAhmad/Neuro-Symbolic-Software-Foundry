from uuid import uuid4

from foundry.agents.security_audit_report_builder import (
    SecurityAuditReportBuilder,
)
from foundry.schemas.security_finding import (
    SecurityFinding,
    SecuritySeverity,
)
from foundry.schemas.security_audit_report import SecurityAuditStatus


def create_finding(severity, line=10):
    return SecurityFinding(
        artifact_id=uuid4(),
        file_path="src/main.py",
        line_number=line,
        rule_id="SEC001",
        severity=severity,
        message="Hardcoded secret detected.",
    )


def test_deduplication_preserves_highest_severity():
    low = create_finding(SecuritySeverity.LOW)

    critical = low.model_copy(
        update={"severity": SecuritySeverity.CRITICAL}
    )

    findings = SecurityAuditReportBuilder.deduplicate(
        [low, critical, low]
    )

    assert len(findings) == 1
    assert findings[0].severity == SecuritySeverity.CRITICAL


def test_report_severity_order_and_status():
    low = create_finding(SecuritySeverity.LOW)
    high = create_finding(SecuritySeverity.HIGH)
    critical = create_finding(SecuritySeverity.CRITICAL)

    report = SecurityAuditReportBuilder.build(
        task_id=uuid4(),
        verification_report_id=uuid4(),
        files_scanned=3,
        findings=[low, high, critical],
    )

    assert report.status == SecurityAuditStatus.BLOCKED
    assert report.findings == (critical, high, low)


def test_clean_report():
    report = SecurityAuditReportBuilder.build(
        task_id=uuid4(),
        verification_report_id=uuid4(),
        files_scanned=5,
        findings=[],
    )

    assert report.status == SecurityAuditStatus.PASSED
    assert report.findings == ()