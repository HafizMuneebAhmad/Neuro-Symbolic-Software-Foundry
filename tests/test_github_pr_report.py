from unittest.mock import Mock
from uuid import uuid4

import pytest
from github import Github

from foundry.core import github_pr_report as module
from foundry.core.github_check_runs import FoundryCheckRun
from foundry.core.sandbox_status_gate import SandboxGateError
from foundry.schemas.github_run import BoundWorkflowRun, GitHubRunBinding
from foundry.schemas.requirements import RequirementInput


@pytest.fixture
def report_case(monkeypatch):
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
        event_name="pull_request",
        pull_request_number=7,
    )
    run = BoundWorkflowRun(
        binding=binding,
        state={
            "requirement": requirement,
            "human_approved": None,
            "workflow_status": "waiting_for_approval",
        },
    )
    check = FoundryCheckRun(check_run_id=9101, binding=binding)

    monkeypatch.setattr(module.VerificationStatusGate, "require_pass", Mock())
    monkeypatch.setattr(module.SecurityAuditStatusGate, "require_pass", Mock())
    monkeypatch.setattr(
        module.SandboxStatusGate,
        "require_pass",
        Mock(side_effect=SandboxGateError("pytest failed")),
    )

    client = Mock(spec=Github)
    pr = client.get_repo.return_value.get_pull.return_value
    pr.base.ref = "main"
    pr.head.sha = binding.commit_sha
    pr.create_issue_comment.return_value.id = 801

    return module.GitHubPRReportPublisher(client), client, pr, run, check


def test_publishes_gate_results_to_bound_pr(report_case):
    publisher, client, pr, run, check = report_case

    assert publisher.publish(run, check) == 801

    client.get_repo.assert_called_once_with(4201)
    client.get_repo.return_value.get_pull.assert_called_once_with(7)
    pr.create_issue_comment.assert_called_once()
    body = pr.create_issue_comment.call_args.args[0]
    assert run.binding.commit_sha in body
    assert "| Verification | Passed |" in body
    assert "| Sandbox tests | Blocked |" in body
    assert "| Human approval | Pending |" in body


def test_changed_pr_head_stops_comment(report_case):
    publisher, _, pr, run, check = report_case
    pr.head.sha = "b" * 40

    with pytest.raises(ValueError, match="changed after dispatch"):
        publisher.publish(run, check)

    pr.create_issue_comment.assert_not_called()