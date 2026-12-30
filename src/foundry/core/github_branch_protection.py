from github import Github, GithubException

from foundry.core.github_check_runs import GitHubCheckRunService
from foundry.core.github_config import GitHubAppConfig
from foundry.schemas.github_run import GitHubRunBinding


class BranchProtectionError(ValueError):
    pass


class GitHubBranchProtection:
    def __init__(self, client: Github, app: GitHubAppConfig) -> None:
        self.client = client
        self.app = app

    def require_governance_check(self, binding: GitHubRunBinding) -> None:
        if binding.installation_id != self.app.installation_id:
            raise BranchProtectionError("Run belongs to another GitHub installation.")

        try:
            repo = self.client.get_repo(binding.repository_id)
            branch = repo.get_branch(binding.base_branch)

            if branch.name != binding.base_branch:
                raise BranchProtectionError("GitHub resolved a different base branch.")

            protection = branch.get_required_status_checks()
        except GithubException as error:
            raise BranchProtectionError(
                f"Could not verify branch protection for {binding.base_branch} "
                f"(GitHub HTTP {error.status})."
            ) from error

        checks = protection.raw_data.get("checks") or []
        for check in checks:
            if (
                check.get("context") == GitHubCheckRunService.CHECK_NAME
                and check.get("app_id") == self.app.app_id
            ):
                return

        raise BranchProtectionError(
            f"{binding.base_branch} must require "
            f"'{GitHubCheckRunService.CHECK_NAME}' from GitHub App {self.app.app_id}."
        )