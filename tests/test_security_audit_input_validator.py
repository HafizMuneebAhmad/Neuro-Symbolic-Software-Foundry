from uuid import uuid4

import pytest

from foundry.agents.security_audit_input_validator import (
    SecurityAuditInputValidator,
)
from foundry.schemas.agent_task import AgentRole, AgentTask
from foundry.schemas.verification_report import (
    VerificationReport,
    VerificationStatus,
    SolverStatus,
)


@pytest.fixture
def report():
    return VerificationReport(
        task_id=uuid4(),
        status=VerificationStatus.PROVEN,
        solver_status=SolverStatus.UNSAT,
        proof_certificate="verified",
        properties_checked=3,
        properties_passed=3,
        execution_time_ms=10,
    )


@pytest.fixture
def task(report):
    return AgentTask(
        assigned_to=AgentRole.SECURITY_AUDITOR,
        description="Audit verified source code.",
        dependencies=[report.task_id],
        input_data={},
    )


def test_reject_dependency_mismatch(task, report):
    task.dependencies = [uuid4()]

    with pytest.raises(ValueError, match="dependency mismatch"):
        SecurityAuditInputValidator.validate_report(task, report)


def test_reject_incomplete_verification(task, report):
    report = report.model_copy(
        update={"properties_passed": 2}
    )

    with pytest.raises(ValueError, match="Incomplete property"):
        SecurityAuditInputValidator.validate_report(task, report)


def test_reject_wrong_agent(task):
    task.assigned_to = AgentRole.CODER

    with pytest.raises(ValueError, match="Invalid security auditor"):
        SecurityAuditInputValidator.validate(task)