from unittest.mock import Mock
from uuid import uuid4

import pytest
from github import Github

from foundry.core import github_commit_builder as module


@pytest.fixture
def build_case(monkeypatch):
    for gate in (
        module.HumanApprovalGate,
        module.SandboxStatusGate,
        module.SecurityAuditStatusGate,
    ):
        monkeypatch.setattr(gate, "require_pass", Mock())

    monkeypatch.setattr(
        module.CodeArtifactCollector,
        "build",
        Mock(return_value={"calculator.py": "value = 5\n"}),
    )

    client = Mock(spec=Github)
    repo = client.get_repo.return_value
    repo.id = 4201
    parent = repo.get_git_commit.return_value
    parent.sha = "a" * 40
    parent.tree.sha = "b" * 40

    base_tree = repo.get_git_tree.return_value
    base_tree.truncated = False
    base_tree.tree = []

    run = Mock()
    run.binding.repository_id = repo.id
    run.binding.commit_sha = parent.sha
    run.binding.request_id = uuid4()

    return module.GitHubCommitBuilder(client), run, repo, client


def test_changed_tree_creates_commit_on_bound_parent(build_case):
    builder, run, repo, _ = build_case
    tree = repo.create_git_tree.return_value
    tree.sha = "c" * 40
    repo.create_git_commit.return_value.sha = "d" * 40

    result = builder.build(run, Mock())

    repo.get_git_commit.assert_called_once_with(run.binding.commit_sha)
    parent = repo.get_git_commit.return_value
    assert repo.create_git_tree.call_args.kwargs["base_tree"] is parent.tree
    repo.create_git_commit.assert_called_once_with(
        message=f"Apply Foundry changes for request {run.binding.request_id}",
        tree=tree,
        parents=[parent],
    )
    assert result == module.GeneratedCommit(4201, parent.sha, "d" * 40, True)


def test_unchanged_tree_skips_commit(build_case):
    builder, run, repo, _ = build_case
    parent = repo.get_git_commit.return_value
    repo.create_git_tree.return_value.sha = parent.tree.sha

    result = builder.build(run, Mock())

    repo.create_git_commit.assert_not_called()
    assert result == module.GeneratedCommit(4201, parent.sha, parent.sha, False)


def test_failed_approval_stops_before_github_access(build_case):
    builder, run, _, client = build_case
    module.HumanApprovalGate.require_pass.side_effect = ValueError("Approval required")

    with pytest.raises(ValueError, match="Approval required"):
        builder.build(run, Mock())

    client.get_repo.assert_not_called()