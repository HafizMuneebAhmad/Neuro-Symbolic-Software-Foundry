import asyncio
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import pytest

from foundry.agents.security_audit_input_validator import (
    SecurityAuditInputValidator,
)
from foundry.agents.security_auditor_agent import SecurityAuditorAgent
from foundry.schemas.agent_result import AgentResultStatus
from foundry.schemas.agent_task import AgentRole, AgentTask
from foundry.schemas.code_artifact import GeneratedFile, ModuleCodeArtifact
from foundry.schemas.security_audit_report import (
    SecurityAuditReport,
    SecurityAuditStatus,
)


@pytest.mark.parametrize(
    ("source", "expected_status"),
    [
        ("value = 10", SecurityAuditStatus.PASSED),
        ('API_KEY = "dummy-value"', SecurityAuditStatus.BLOCKED),
    ],
)
def test_completed_scan_returns_linked_report(source, expected_status):
    task = AgentTask(
        assigned_to=AgentRole.SECURITY_AUDITOR,
        description="Audit verified source code.",
        input_data={},
    )
    artifact = ModuleCodeArtifact(
        task_id=uuid4(),
        module_name="core",
        files=[GeneratedFile(file_path="src/main.py", content=source)],
    )
    verification_id = uuid4()
    inputs = SimpleNamespace(
        code_artifacts=[artifact],
        verification_report=SimpleNamespace(report_id=verification_id),
    )

    with patch.object(SecurityAuditInputValidator, "validate", return_value=inputs):
        result = asyncio.run(SecurityAuditorAgent().execute(task))

    report = SecurityAuditReport.model_validate(
        result.output_data["security_audit_report"]
    )

    assert result.status == AgentResultStatus.SUCCESS
    assert result.agent == AgentRole.SECURITY_AUDITOR
    assert result.task_id == report.task_id == task.task_id
    assert report.verification_report_id == verification_id
    assert report.files_scanned == 1
    assert report.status == expected_status


def test_invalid_input_stops_before_scan():
    agent = SecurityAuditorAgent()
    task = AgentTask(
        assigned_to=AgentRole.SECURITY_AUDITOR,
        description="Audit verified source code.",
        input_data={},
    )

    with patch.object(agent.engine, "scan") as scan:
        with pytest.raises(ValueError):
            asyncio.run(agent.execute(task))

    scan.assert_not_called()