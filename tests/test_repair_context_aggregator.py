from uuid import uuid4

import pytest

from foundry.core.repair_context_aggregator import RepairContextAggregator
from foundry.schemas.sandbox_execution import SandboxExecutionReport
from foundry.schemas.security_audit_report import SecurityAuditReport
from foundry.schemas.verification_property import VerificationPlan
from foundry.schemas.verification_report import VerificationReport


def make_verification(status):
    report = VerificationReport(
        task_id=uuid4(),
        status=status,
        solver_status="unsat" if status == "proven" else "unknown",
        proof_certificate="test-certificate" if status == "proven" else None,
        error_message="Verifier failed" if status == "error" else None,
        properties_checked=1,
        properties_passed=int(status == "proven"),
        execution_time_ms=1.0,
    )
    plan = VerificationPlan(
        specification_id=uuid4(),
        properties=[
            {
                "constraint_id": "result_non_negative",
                "target": {
                    "module_name": "balance",
                    "file_path": "src/balance.py",
                    "function_name": "balance",
                    "parameters": ["amount"],
                },
            }
        ],
    )
    return report, plan


def test_passed_verification_and_audit_preserve_sandbox_failure():
    verification = make_verification("proven")
    audit = SecurityAuditReport(
        task_id=uuid4(),
        verification_report_id=verification[0].report_id,
        files_scanned=1,
        findings=(),
    )
    sandbox_task_id = uuid4()
    checks = {
        name: {
            "task_id": sandbox_task_id,
            "status": "passed",
            "exit_code": 0,
            "duration_seconds": 0.1,
        }
        for name in ("compile", "ruff", "mypy", "pytest")
    }
    checks["pytest"].update(status="failed", exit_code=1, stdout="1 failed")
    sandbox = SandboxExecutionReport(task_id=sandbox_task_id, checks=checks)

    (item,) = RepairContextAggregator.collect(
        verification=verification,
        security_report=audit,
        sandbox_report=sandbox,
    )

    assert (item.source, item.source_task_id, item.check_name) == (
        "sandbox", sandbox_task_id, "pytest"
    )
    assert item.artifact_id is None


def test_rejects_audit_from_a_different_verification_report():
    audit = SecurityAuditReport(
        task_id=uuid4(),
        verification_report_id=uuid4(),
        files_scanned=1,
        findings=(),
    )

    with pytest.raises(ValueError, match="different verification report"):
        RepairContextAggregator.collect(
            verification=make_verification("proven"),
            security_report=audit,
        )


@pytest.mark.parametrize(
    ("status", "failure"),
    [("unknown", "inconclusive"), ("error", "verifier_error")],
)
def test_unresolved_verification_cannot_be_treated_as_a_clean_result(status, failure):
    with pytest.raises(ValueError, match=failure):
        RepairContextAggregator.collect(verification=make_verification(status))