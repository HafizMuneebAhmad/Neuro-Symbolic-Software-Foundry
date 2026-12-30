from unittest.mock import patch
from uuid import uuid4

import pytest

from foundry.core.github_check_runs import FoundryCheckRun
from foundry.core.verification_status_gate import (
    VerificationGateError,
    VerificationStatusGate,
)
from foundry.schemas.agent_task import AgentRole, AgentTask, TaskStatus
from foundry.schemas.code_artifact import GeneratedFile, ModuleCodeArtifact
from foundry.schemas.github_run import BoundWorkflowRun, GitHubRunBinding
from foundry.schemas.requirements import RequirementInput
from foundry.schemas.verification_report import VerificationReport


@pytest.fixture
def gate_case():
    requirement = RequirementInput(
        description="Implement integer addition for the calculator.",
        acceptance_criteria=["Adding 2 and 3 returns 5."],
    )
    artifact = ModuleCodeArtifact(
        task_id=uuid4(),
        module_name="calculator",
        files=[GeneratedFile(file_path="calculator.py", content="value = 5\n")],
    )
    task = AgentTask(
        assigned_to=AgentRole.VERIFIER,
        description="Verify generated calculator code.",
        status=TaskStatus.COMPLETED,
        input_data={"code_artifacts": [artifact.model_dump(mode="json")]},
    )
    report = VerificationReport(
        task_id=task.task_id,
        status="proven",
        solver_status="unsat",
        proof_certificate="test-certificate",
        properties_checked=1,
        properties_passed=1,
        execution_time_ms=1.0,
    )
    binding = GitHubRunBinding(
        request_id=requirement.request_id,
        installation_id=202,
        repository_id=4201,
        base_branch="main",
        commit_sha="a" * 40,
        event_name="push",
    )
    run = BoundWorkflowRun(
        binding=binding,
        state={
            "requirement": requirement,
            "tasks": {str(task.task_id): task},
            "verification_reports": {str(report.report_id): report},
        },
    )
    check = FoundryCheckRun(check_run_id=9101, binding=binding)

    with patch(
        "foundry.core.verification_status_gate.CodeArtifactCollector.collect",
        return_value=[artifact],
    ) as collect:
        yield run, check, report, artifact, collect


def test_accepts_current_proven_report(gate_case):
    run, check, report, _, _ = gate_case

    assert VerificationStatusGate.require_pass(run, check) is report


def test_old_proof_cannot_approve_repaired_artifact(gate_case):
    run, check, _, artifact, collect = gate_case
    repaired = artifact.model_copy(
        update={
            "artifact_id": uuid4(),
            "files": [GeneratedFile(file_path="calculator.py", content="value = 6\n")],
        }
    )
    collect.return_value = [repaired]

    with pytest.raises(VerificationGateError, match="current artifacts"):
        VerificationStatusGate.require_pass(run, check)


def test_unknown_verification_blocks_gate(gate_case):
    run, check, report, _, _ = gate_case
    unknown = VerificationReport(
        task_id=report.task_id,
        status="unknown",
        solver_status="unknown",
        properties_checked=1,
        properties_passed=0,
        execution_time_ms=1.0,
    )
    run.state["verification_reports"] = {str(unknown.report_id): unknown}

    with pytest.raises(VerificationGateError, match="did not pass verification"):
        VerificationStatusGate.require_pass(run, check)