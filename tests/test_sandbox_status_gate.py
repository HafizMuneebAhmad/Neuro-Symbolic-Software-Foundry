from uuid import uuid4

import pytest

from foundry.core.github_check_runs import FoundryCheckRun
from foundry.core.sandbox_status_gate import SandboxGateError, SandboxStatusGate
from foundry.schemas.github_run import BoundWorkflowRun, GitHubRunBinding
from foundry.schemas.requirements import RequirementInput
from foundry.schemas.sandbox_execution import (
    SandboxExecutionReport,
    SandboxExecutionResult,
)


@pytest.fixture
def gate_case():
    requirement = RequirementInput(
        description="Implement integer addition for the calculator.",
        acceptance_criteria=["Adding 2 and 3 returns 5."],
    )
    binding = GitHubRunBinding(
        request_id=requirement.request_id,
        installation_id=202,
        repository_id=4201,
        base_branch="main",
        commit_sha="a" * 40,
        event_name="push",
    )
    sandbox_id = uuid4()
    report = SandboxExecutionReport(
        task_id=sandbox_id,
        checks={
            name: SandboxExecutionResult(
                task_id=sandbox_id,
                status="passed",
                exit_code=0,
                duration_seconds=0.1,
            )
            for name in ("compile", "ruff", "mypy", "pytest")
        },
    )
    run = BoundWorkflowRun(
        binding=binding,
        state={
            "requirement": requirement,
            "sandbox_reports": {str(sandbox_id): report},
        },
    )
    return run, FoundryCheckRun(check_run_id=9101, binding=binding), report


def test_accepts_all_four_passed_checks(gate_case):
    run, check, report = gate_case

    assert SandboxStatusGate.require_pass(run, check) == report


@pytest.mark.parametrize(
    ("status", "exit_code"),
    [("failed", 1), ("timed_out", None), ("error", None)],
)
def test_one_unsuccessful_check_blocks_gate(gate_case, status, exit_code):
    run, check, report = gate_case
    report.checks["pytest"] = SandboxExecutionResult(
        task_id=report.task_id,
        status=status,
        exit_code=exit_code,
        duration_seconds=0.1,
    )

    with pytest.raises(SandboxGateError, match=f"pytest={status}"):
        SandboxStatusGate.require_pass(run, check)


def test_rejects_report_stored_under_another_task_id(gate_case):
    run, check, report = gate_case
    run.state["sandbox_reports"] = {str(uuid4()): report}

    with pytest.raises(SandboxGateError, match="key does not match"):
        SandboxStatusGate.require_pass(run, check)


def test_rejects_missing_report(gate_case):
    run, check, _ = gate_case
    run.state["sandbox_reports"] = {}

    with pytest.raises(SandboxGateError, match="Expected one"):
        SandboxStatusGate.require_pass(run, check)