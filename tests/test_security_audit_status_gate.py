from unittest.mock import Mock, patch
from uuid import uuid4

import pytest

from foundry.core.github_check_runs import FoundryCheckRun
from foundry.core.security_audit_status_gate import (
    SecurityAuditGateError,
    SecurityAuditStatusGate,
)
from foundry.core.verification_status_gate import VerificationStatusGate
from foundry.schemas.agent_result import AgentResult
from foundry.schemas.agent_task import AgentRole, AgentTask, TaskStatus
from foundry.schemas.github_run import BoundWorkflowRun
from foundry.schemas.security_audit_report import SecurityAuditReport
from foundry.schemas.verification_report import VerificationReport
from foundry.core.verification_status_gate import VerificationStatusGate


@pytest.fixture
def audit_case():
    proof = VerificationReport(
        task_id=uuid4(),
        status="proven",
        solver_status="unsat",
        proof_certificate="test-certificate",
        properties_checked=1,
        properties_passed=1,
        execution_time_ms=1.0,
    )
    task = AgentTask(
        assigned_to=AgentRole.SECURITY_AUDITOR,
        description="Audit the verified calculator artifacts.",
        dependencies=[proof.task_id],
        status=TaskStatus.COMPLETED,
        input_data={"verification_report": proof.model_dump(mode="json")},
    )
    report = SecurityAuditReport(
        task_id=task.task_id,
        verification_report_id=proof.report_id,
        files_scanned=1,
        findings=(),
    )
    result = AgentResult(
        task_id=task.task_id,
        agent=AgentRole.SECURITY_AUDITOR,
        status="success",
        output_data={"security_audit_report": report.model_dump(mode="json")},
        execution_time_ms=1.0,
    )

    run = Mock(spec=BoundWorkflowRun)
    run.state = {
        "current_stage": "human_review",
        "tasks": {str(task.task_id): task},
        "agent_results": {str(result.result_id): result},
    }
    check = Mock(spec=FoundryCheckRun)

    with patch.object(VerificationStatusGate, "require_pass", return_value=proof):
        yield run, check, result.output_data["security_audit_report"]
        
def test_accepts_audit_linked_to_current_proof(audit_case):
    run, check, payload = audit_case

    report = SecurityAuditStatusGate.require_pass(run, check)

    assert str(report.report_id) == payload["report_id"]


def test_high_finding_blocks_successful_auditor_result(audit_case):
    run, check, payload = audit_case
    payload["findings"] = [{
        "artifact_id": str(uuid4()),
        "file_path": "calculator.py",
        "line_number": 1,
        "rule_id": "SEC001",
        "severity": "high",
        "message": "Sensitive value found in source.",
    }]

    with pytest.raises(SecurityAuditGateError, match="Security audit blocked"):
        SecurityAuditStatusGate.require_pass(run, check)


def test_rejects_passing_audit_from_another_proof(audit_case):
    run, check, payload = audit_case
    payload["verification_report_id"] = str(uuid4())

    with pytest.raises(SecurityAuditGateError, match="identity mismatch"):
        SecurityAuditStatusGate.require_pass(run, check)        