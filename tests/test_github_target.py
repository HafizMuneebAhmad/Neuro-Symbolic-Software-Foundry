from unittest.mock import Mock

import pytest
from github import Github

from foundry.core.github_config import GitHubRepositoryConfig
from foundry.core.github_target import GitHubTargetValidator, ValidatedGitHubTarget


@pytest.fixture
def validator():
    config = GitHubRepositoryConfig(
        owner="foundry-team",
        name="software-foundry",
        base_branch="release/v1",
    )
    return GitHubTargetValidator(config)


def test_returns_verified_repository_identity_and_branch(validator):
    client = Mock(spec=Github)
    repository = client.get_repo.return_value
    repository.id = 4201
    repository.full_name = "Foundry-Team/software-foundry"
    repository.get_branch.return_value.name = "release/v1"

    target = validator.validate(
        client,
        full_name="FOUNDRY-TEAM/software-foundry",
        branch="release/v1",
    )

    client.get_repo.assert_called_once_with("foundry-team/software-foundry")
    repository.get_branch.assert_called_once_with("release/v1")
    assert target == ValidatedGitHubTarget(
        repository_id=4201,
        full_name="Foundry-Team/software-foundry",
        branch="release/v1",
    )


@pytest.mark.parametrize(
    ("full_name", "branch"),
    [
        ("other-team/software-foundry", "release/v1"),
        ("foundry-team/software-foundry", "Release/v1"),
    ],
)
def test_wrong_target_is_rejected_before_api_call(validator, full_name, branch):
    client = Mock(spec=Github)

    with pytest.raises(ValueError, match="does not match"):
        validator.validate(client, full_name=full_name, branch=branch)

    client.get_repo.assert_not_called()


def test_rejects_repository_that_github_resolves_under_a_new_name(validator):
    client = Mock(spec=Github)
    repository = client.get_repo.return_value
    repository.full_name = "foundry-team/renamed-project"

    with pytest.raises(ValueError, match="resolved a different repository"):
        validator.validate(
            client,
            full_name="foundry-team/software-foundry",
            branch="release/v1",
        )

    repository.get_branch.assert_not_called()