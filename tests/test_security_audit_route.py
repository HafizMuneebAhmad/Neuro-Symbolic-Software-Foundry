from uuid import uuid4

import pytest

from foundry.graph.security_audit_route import SecurityAuditRouter
from foundry.schemas.security_audit_report import SecurityAuditReport
from foundry.schemas.security_finding import SecurityFinding


@pytest.mark.parametrize(
    ("severities", "expected_route"),
    [
        ((), "success"),
        (("low", "medium"), "success"),
        (("medium", "high"), "repair"),
        (("critical",), "repair"),
    ],
)
def test_selects_route_from_audit_report(severities, expected_route):
    artifact_id = uuid4()
    findings = tuple(
        SecurityFinding(
            artifact_id=artifact_id,
            file_path="src/export.py",
            line_number=line,
            rule_id="unsafe_export",
            severity=severity,
            message="Review the export operation.",
        )
        for line, severity in enumerate(severities, start=1)
    )
    report = SecurityAuditReport(
        task_id=uuid4(),
        verification_report_id=uuid4(),
        files_scanned=1,
        findings=findings,
    )

    assert SecurityAuditRouter.select(report) == expected_route