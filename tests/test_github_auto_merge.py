from dataclasses import replace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from github import Github

from foundry.core import github_auto_merge as module
from foundry.core.github_check_runs import FoundryCheckRun
from foundry.core.github_commit_builder import GeneratedCommit
from foundry.core.github_config import GitHubConfig
from foundry.schemas.github_run import BoundWorkflowRun, GitHubRunBinding


@pytest.fixture
def merge_case(monkeypatch):
    config = GitHubConfig.model_validate({
        "app": {"app_id": 101, "installation_id": 202},
        "repository": {
            "owner": "foundry-team",
            "name": "demo",
            "base_branch": "main",
            "allow_auto_merge": True,
        },
    })
    binding = GitHubRunBinding(
        request_id=uuid4(),
        installation_id=202,
        repository_id=4201,
        base_branch="main",
        commit_sha="a" * 40,
        event_name="pull_request",
        pull_request_number=7,
    )
    run = BoundWorkflowRun(binding=binding, state={})
    check = FoundryCheckRun(check_run_id=9101, binding=binding)
    generated = GeneratedCommit(4201, binding.commit_sha, binding.commit_sha, False)

    for gate in (
        module.HumanApprovalGate,
        module.SandboxStatusGate,
        module.SecurityAuditStatusGate,
    ):
        monkeypatch.setattr(gate, "require_pass", Mock())

    client = Mock(spec=Github)
    repo = client.get_repo.return_value
    repo.full_name = "foundry-team/demo"

    branch = repo.get_branch.return_value
    branch.name = "main"
    branch.get_required_status_checks.return_value.raw_data = {
        "checks": [{"context": "Foundry / Governance", "app_id": 101}]
    }

    pr = repo.get_pull.return_value
    pr.state = "open"
    pr.draft = False
    pr.base.ref = "main"
    pr.head.sha = binding.commit_sha
    pr.merge.return_value.merged = True
    pr.merge.return_value.sha = "c" * 40

    remote = repo.get_check_run.return_value
    remote.raw_data = {"app": {"id": 101}}
    remote.name = "Foundry / Governance"
    remote.head_sha = binding.commit_sha
    remote.external_id = str(binding.request_id)
    remote.status = "queued"

    return module.ApprovedAutoMerge(client, config), run, check, generated, pr, remote


def test_completes_bound_check_and_merges_exact_head(merge_case):
    service, run, check, generated, pr, remote = merge_case

    assert service.merge(run, check, generated) == "c" * 40

    remote.edit.assert_called_once_with(status="completed", conclusion="success")
    pr.merge.assert_called_once_with(sha=run.binding.commit_sha, merge_method="merge")


@pytest.mark.parametrize("reason", ["disabled", "new-commit", "stale-head", "wrong-check"])
def test_blocked_policy_never_marks_success_or_merges(merge_case, reason):
    service, run, check, generated, pr, remote = merge_case

    if reason == "disabled":
        service.config.repository.allow_auto_merge = False
    elif reason == "new-commit":
        generated = replace(generated, created=True, commit_sha="b" * 40)
    elif reason == "stale-head":
        pr.head.sha = "b" * 40
    else:
        remote.external_id = str(uuid4())

    with pytest.raises(module.AutoMergeBlocked):
        service.merge(run, check, generated)

    remote.edit.assert_not_called()
    pr.merge.assert_not_called()