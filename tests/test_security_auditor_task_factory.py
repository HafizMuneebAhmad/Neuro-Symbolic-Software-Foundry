from unittest.mock import patch

import pytest
from uuid import uuid4

from foundry.agents.security_auditor_task_factory import (
    SecurityAuditorTaskFactory,
)
from foundry.graph.state_validator import FoundryStateValidator
from foundry.graph.verification_report_synchronizer import (
    VerificationReportStateSynchronizer,
)
from foundry.schemas.agent_task import (
    AgentRole,
    AgentTask,
    TaskStatus,
)
from foundry.schemas.agent_result import (
    AgentResult,
    AgentResultStatus,
)
from foundry.schemas.verification_report import (
    VerificationReport,
    VerificationStatus,
    SolverStatus,
)


@pytest.fixture
def audit_state():
    task = AgentTask(
        assigned_to=AgentRole.VERIFIER,
        description="Verify generated code.",
        status=TaskStatus.COMPLETED,
        input_data={
            "requirement": {},
            "architecture": {},
            "formal_specification": {},
            "code_artifacts": [],
        },
    )

    report = VerificationReport(
        task_id=task.task_id,
        status=VerificationStatus.PROVEN,
        solver_status=SolverStatus.UNSAT,
        proof_certificate="verified",
        properties_checked=2,
        properties_passed=2,
        execution_time_ms=10,
    )
    
    target = {
        "module_name": "core",
        "file_path": "src/main.py",
        "function_name": "calculate",
        "parameters": ["x"],
    }
    properties = [
        {
            "property_id": str(uuid4()),
            "constraint_id": constraint_id,
            "target": target,
        }
        for constraint_id in ("POST_VALUE", "POST_RANGE")
    ]

    result = AgentResult(
        task_id=task.task_id,
        agent=AgentRole.VERIFIER,
        status=AgentResultStatus.SUCCESS,
        execution_time_ms=10,
        output_data={
            "verification_plan": {
                "plan_id": str(uuid4()),
                "specification_id": str(uuid4()),
                "properties": properties,
            },
            "verification_report": report.model_dump(mode="json"),
            "property_results": [
                {**prop, "passed": True}
                for prop in properties
            ],
        },
    )

    return {
        "current_stage": "security_audit",
        "workflow_status": "running",
        "tasks": {str(task.task_id): task},
        "agent_results": {str(result.result_id): result},
        "verification_reports": {
            str(report.report_id): report
        },
    }


def test_create_security_auditor_task(audit_state):
    with (
        patch.object(FoundryStateValidator, "validate"),
        patch.object(
            VerificationReportStateSynchronizer,
            "validate_task_payload",
        ),
    ):
        task = SecurityAuditorTaskFactory.create(audit_state)

    verifier = next(iter(audit_state["tasks"].values()))

    assert task.assigned_to == AgentRole.SECURITY_AUDITOR
    assert task.dependencies == [verifier.task_id]
    assert task.input_data["verification_report"]["status"] == "proven"


def test_reject_unproven_report(audit_state):
    verifier = next(iter(audit_state["tasks"].values()))
    report = next(iter(audit_state["verification_reports"].values()))

    audit_state["verification_reports"][str(report.report_id)] = (
        report.model_copy(
            update={"status": VerificationStatus.UNKNOWN}
        )
    )

    with pytest.raises(ValueError, match="Proven verification"):
        SecurityAuditorTaskFactory.resolve_verification_report(
            audit_state,
            verifier,
        )


def test_reject_tampered_report(audit_state):
    verifier = next(iter(audit_state["tasks"].values()))
    result = next(iter(audit_state["agent_results"].values()))

    result.output_data["verification_report"]["properties_passed"] = 0

    with pytest.raises(ValueError, match="payload mismatch"):
        SecurityAuditorTaskFactory.resolve_verification_report(
            audit_state,
            verifier,
        )