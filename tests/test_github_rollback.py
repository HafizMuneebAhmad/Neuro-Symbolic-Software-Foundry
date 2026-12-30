from unittest.mock import Mock
from uuid import uuid4

import pytest
from github import Github, GithubException

from foundry.core.github_rollback import GitHubRollbackService, RollbackBlocked
from foundry.schemas.github_run import GitHubRunBinding


@pytest.fixture
def rollback_case():
    head_sha, merge_sha, previous_sha = "a" * 40, "b" * 40, "c" * 40
    binding = GitHubRunBinding(
        request_id=uuid4(),
        installation_id=202,
        repository_id=4201,
        base_branch="main",
        commit_sha=head_sha,
        event_name="pull_request",
        pull_request_number=7,
    )
    client = Mock(spec=Github)
    repo = client.get_repo.return_value
    repo.owner.login = "foundry-team"

    deployment = repo.get_deployment.return_value
    deployment.id = 501
    deployment.environment = "production"
    deployment.sha = merge_sha
    deployment.get_statuses.return_value = [Mock(state="failure")]
    repo.get_deployments.return_value = [deployment]

    original = repo.get_pull.return_value
    original.merged = True
    original.base.ref = "main"
    original.head.sha = head_sha
    original.merge_commit_sha = merge_sha

    branch = repo.get_branch.return_value
    branch.name = "main"
    branch.commit.sha = merge_sha

    previous = Mock(sha=previous_sha)
    merge = Mock(sha=merge_sha, parents=[previous, Mock(sha=head_sha)])
    repo.get_git_commit.side_effect = {merge_sha: merge, previous_sha: previous}.__getitem__
    repo.get_git_ref.side_effect = GithubException(404, {}, {})
    repo.create_git_commit.return_value.sha = "d" * 40
    repo.get_pulls.return_value = []
    repo.create_pull.return_value.number = 12

    service = GitHubRollbackService(client, environment="production")
    return service, binding, repo, merge, previous


def test_failure_opens_draft_restoring_first_parent_tree(rollback_case):
    service, binding, repo, merge, previous = rollback_case

    assert service.handle(binding, deployment_id=501, merge_sha=merge.sha) == 12

    repo.create_git_commit.assert_called_once_with(
        message=f"Restore tree before merge {merge.sha}",
        tree=previous.tree,
        parents=[merge],
    )
    repo.create_git_ref.assert_called_once_with(
        ref="refs/heads/foundry/rollback-501",
        sha="d" * 40,
    )
    assert repo.create_pull.call_args.kwargs["draft"] is True
    assert repo.create_pull.call_args.kwargs["base"] == "main"


def test_old_deployment_failure_is_ignored(rollback_case):
    service, binding, repo, merge, _ = rollback_case
    repo.get_deployments.return_value = [Mock(id=502)]

    assert service.handle(binding, deployment_id=501, merge_sha=merge.sha) is None

    repo.create_git_commit.assert_not_called()
    repo.create_pull.assert_not_called()


def test_moved_base_blocks_rollback(rollback_case):
    service, binding, repo, merge, _ = rollback_case
    repo.get_branch.return_value.commit.sha = "e" * 40

    with pytest.raises(RollbackBlocked, match="Base branch moved"):
        service.handle(binding, deployment_id=501, merge_sha=merge.sha)

    repo.create_git_ref.assert_not_called()