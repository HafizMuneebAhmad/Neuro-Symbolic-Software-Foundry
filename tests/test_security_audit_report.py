from uuid import uuid4

import pytest
from pydantic import ValidationError

from foundry.schemas.security_audit_report import (
    SecurityAuditReport,
    SecurityAuditStatus,
)
from foundry.schemas.security_finding import (
    SecurityFinding,
    SecuritySeverity,
)


@pytest.fixture
def report_data():
    return {
        "task_id": uuid4(),
        "verification_report_id": uuid4(),
        "files_scanned": 5,
        "findings": [],
    }


def create_finding(
    severity: SecuritySeverity,
) -> SecurityFinding:
    return SecurityFinding(
        artifact_id=uuid4(),
        file_path="src/main.py",
        line_number=10,
        rule_id="SEC001",
        severity=severity,
        message="Security policy violation.",
    )


def test_clean_report(report_data):
    report = SecurityAuditReport(**report_data)

    assert report.status == SecurityAuditStatus.PASSED
    assert report.files_scanned == 5
    assert report.findings == ()
    assert report.report_id is not None
    assert report.created_at.tzinfo is not None


@pytest.mark.parametrize(
    "severity",
    [
        SecuritySeverity.LOW,
        SecuritySeverity.MEDIUM,
    ],
)
def test_non_blocking_findings(report_data, severity):
    report_data["findings"] = [
        create_finding(severity)
    ]

    report = SecurityAuditReport(**report_data)

    assert report.status == SecurityAuditStatus.PASSED
    assert len(report.findings) == 1


@pytest.mark.parametrize(
    "severity",
    [
        SecuritySeverity.HIGH,
        SecuritySeverity.CRITICAL,
    ],
)
def test_blocking_findings(report_data, severity):
    report_data["findings"] = [
        create_finding(severity)
    ]

    report = SecurityAuditReport(**report_data)

    assert report.status == SecurityAuditStatus.BLOCKED


def test_mixed_severity_findings(report_data):
    report_data["findings"] = [
        create_finding(SecuritySeverity.LOW),
        create_finding(SecuritySeverity.MEDIUM),
        create_finding(SecuritySeverity.HIGH),
        create_finding(SecuritySeverity.CRITICAL),
    ]

    report = SecurityAuditReport(**report_data)

    assert report.status == SecurityAuditStatus.BLOCKED
    assert len(report.findings) == 4


@pytest.mark.parametrize(
    "value",
    [0, -1, True, "5", 2.5],
)
def test_invalid_files_scanned(report_data, value):
    report_data["files_scanned"] = value

    with pytest.raises(ValidationError):
        SecurityAuditReport(**report_data)


@pytest.mark.parametrize(
    "field",
    [
        "task_id",
        "verification_report_id",
        "report_id",
    ],
)
def test_invalid_uuid(report_data, field):
    report_data[field] = "invalid-uuid"

    with pytest.raises(ValidationError):
        SecurityAuditReport(**report_data)


def test_missing_findings(report_data):
    del report_data["findings"]

    with pytest.raises(ValidationError):
        SecurityAuditReport(**report_data)


def test_manual_status_override_rejected(report_data):
    report_data["findings"] = [
        create_finding(SecuritySeverity.CRITICAL)
    ]

    report_data["status"] = "passed"

    with pytest.raises(ValidationError):
        SecurityAuditReport(**report_data)


def test_unique_report_ids(report_data):
    first = SecurityAuditReport(**report_data)
    second = SecurityAuditReport(**report_data)

    assert first.report_id != second.report_id


def test_report_serialization(report_data):
    report_data["findings"] = [
        create_finding(SecuritySeverity.HIGH)
    ]

    report = SecurityAuditReport(**report_data)

    payload = report.model_dump(mode="json")

    assert payload["report_id"] == str(report.report_id)
    assert payload["findings"][0]["severity"] == "high"
    assert "status" not in payload

    restored = SecurityAuditReport.model_validate(payload)

    assert restored == report
    assert restored.status == SecurityAuditStatus.BLOCKED