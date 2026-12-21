from uuid import uuid4

import pytest
from pydantic import ValidationError

from foundry.schemas.security_finding import (
    SecurityFinding,
    SecuritySeverity,
)


@pytest.fixture
def finding_data():
    return {
        "artifact_id": uuid4(),
        "file_path": "src/main.py",
        "line_number": 12,
        "rule_id": "SEC001",
        "severity": SecuritySeverity.HIGH,
        "message": "Possible hardcoded secret.",
    }


def test_valid_security_finding(finding_data):
    finding = SecurityFinding(**finding_data)

    assert finding.artifact_id == finding_data["artifact_id"]
    assert finding.file_path == "src/main.py"
    assert finding.line_number == 12
    assert finding.rule_id == "SEC001"
    assert finding.severity == SecuritySeverity.HIGH


@pytest.mark.parametrize(
    "severity",
    list(SecuritySeverity),
)
def test_valid_severity_levels(finding_data, severity):
    finding_data["severity"] = severity

    finding = SecurityFinding(**finding_data)

    assert finding.severity == severity.value


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("artifact_id", "invalid-uuid"),
        ("file_path", ""),
        ("file_path", "   "),
        ("line_number", 0),
        ("line_number", -1),
        ("line_number", True),
        ("line_number", "12"),
        ("rule_id", ""),
        ("severity", "urgent"),
        ("message", "   "),
    ],
)
def test_invalid_security_finding(
    finding_data,
    field,
    value,
):
    finding_data[field] = value

    with pytest.raises(ValidationError):
        SecurityFinding(**finding_data)


def test_extra_fields_forbidden(finding_data):
    finding_data["raw_secret"] = "example"

    with pytest.raises(ValidationError):
        SecurityFinding(**finding_data)


def test_assignment_validation(finding_data):
    finding = SecurityFinding(**finding_data)

    with pytest.raises(ValidationError):
        finding.line_number = -5


def test_security_finding_serialization(finding_data):
    finding = SecurityFinding(**finding_data)

    payload = finding.model_dump(mode="json")

    assert payload["artifact_id"] == str(finding.artifact_id)
    assert payload["severity"] == "high"

    restored = SecurityFinding.model_validate(payload)

    assert restored == finding