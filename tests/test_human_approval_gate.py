from uuid import uuid4

import pytest

from foundry.core.github_check_runs import FoundryCheckRun
from foundry.core.human_approval_gate import HumanApprovalGate, HumanApprovalGateError
from foundry.schemas.github_run import BoundWorkflowRun, GitHubRunBinding
from foundry.schemas.requirements import RequirementInput


@pytest.fixture
def approved_case():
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
    run = BoundWorkflowRun(
        binding=binding,
        state={
            "requirement": requirement,
            "human_approved": True,
            "current_stage": "completed",
            "workflow_status": "completed",
        },
    )
    return run, FoundryCheckRun(check_run_id=9101, binding=binding)


def test_accepts_completed_approved_run(approved_case):
    run, check = approved_case
    HumanApprovalGate.require_pass(run, check)


@pytest.mark.parametrize(
    ("approved", "stage", "status"),
    [
        (None, "human_review", "waiting_for_approval"),
        (False, "human_review", "failed"),
        (True, "human_review", "completed"),
        (True, "completed", "failed"),
        (1, "completed", "completed"),
    ],
    ids=["pending", "rejected", "wrong-stage", "wrong-status", "non-boolean"],
)
def test_requires_explicit_approval_and_completed_state(
    approved_case, approved, stage, status
):
    run, check = approved_case
    run.state.update(
        human_approved=approved,
        current_stage=stage,
        workflow_status=status,
    )

    with pytest.raises(HumanApprovalGateError):
        HumanApprovalGate.require_pass(run, check)


def test_approval_cannot_be_reused_for_another_commit(approved_case):
    run, check = approved_case
    other_check = FoundryCheckRun(
        check_run_id=check.check_run_id,
        binding=check.binding.model_copy(update={"commit_sha": "b" * 40}),
    )

    with pytest.raises(HumanApprovalGateError, match="identity mismatch"):
        HumanApprovalGate.require_pass(run, other_check)