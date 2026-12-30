from unittest.mock import Mock
from uuid import uuid4

import pytest
from github import Github

from foundry.core.github_check_runs import GitHubCheckRunService
from foundry.schemas.github_run import BoundWorkflowRun, GitHubRunBinding
from foundry.schemas.requirements import RequirementInput


@pytest.fixture
def bound_run():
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
    )
    return BoundWorkflowRun(binding=binding, state={"requirement": requirement})


def test_creates_queued_check_on_bound_commit(bound_run):
    client = Mock(spec=Github)
    repository = client.get_repo.return_value
    repository.create_check_run.return_value.id = 9101

    created = GitHubCheckRunService(client).create(bound_run)

    client.get_repo.assert_called_once_with(4201)
    repository.create_check_run.assert_called_once_with(
        name="Foundry / Governance",
        head_sha="a" * 40,
        external_id=str(bound_run.binding.request_id),
        status="queued",
    )
    assert created.check_run_id == 9101
    assert created.binding == bound_run.binding


def test_mismatched_request_is_rejected_before_github_call(bound_run):
    client = Mock(spec=Github)
    other_requirement = bound_run.state["requirement"].model_copy(
        update={"request_id": uuid4()}
    )
    mismatched = BoundWorkflowRun(
        binding=bound_run.binding,
        state={"requirement": other_requirement},
    )

    with pytest.raises(ValueError, match="bound request"):
        GitHubCheckRunService(client).create(mismatched)

    client.get_repo.assert_not_called()