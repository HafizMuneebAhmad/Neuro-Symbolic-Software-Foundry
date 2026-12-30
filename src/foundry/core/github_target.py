from dataclasses import dataclass

from github import Github

from foundry.core.github_config import GitHubRepositoryConfig


@dataclass(frozen=True)
class ValidatedGitHubTarget:
    repository_id: int
    full_name: str
    branch: str


class GitHubTargetValidator:
    def __init__(self, config: GitHubRepositoryConfig) -> None:
        self.config = config

    def validate(
        self,
        client: Github,
        *,
        full_name: str,
        branch: str,
    ) -> ValidatedGitHubTarget:
        expected_repo = f"{self.config.owner}/{self.config.name}"
        expected_branch = self.config.base_branch

        if full_name.casefold() != expected_repo.casefold():
            raise ValueError("Repository does not match the configured repository.")

        if branch != expected_branch:
            raise ValueError("Branch does not match the configured base branch.")

        repository = client.get_repo(expected_repo)
        if repository.full_name.casefold() != expected_repo.casefold():
            raise ValueError("GitHub resolved a different repository.")

        remote_branch = repository.get_branch(expected_branch)
        if remote_branch.name != expected_branch:
            raise ValueError("GitHub resolved a different branch.")

        return ValidatedGitHubTarget(
            repository_id=repository.id,
            full_name=repository.full_name,
            branch=remote_branch.name,
        )