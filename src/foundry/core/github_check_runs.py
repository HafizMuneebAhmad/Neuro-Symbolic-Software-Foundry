from dataclasses import dataclass

from github import Github

from foundry.schemas.github_run import BoundWorkflowRun, GitHubRunBinding


@dataclass(frozen=True)
class FoundryCheckRun:
    check_run_id: int
    binding: GitHubRunBinding


class GitHubCheckRunService:
    CHECK_NAME = "Foundry / Governance"

    def __init__(self, client: Github) -> None:
        self.client = client

    def create(self, run: BoundWorkflowRun) -> FoundryCheckRun:
        binding = run.binding
        requirement = run.state.get("requirement")

        if requirement is None or requirement.request_id != binding.request_id:
            raise ValueError("Workflow state does not match the bound request.")

        repository = self.client.get_repo(binding.repository_id)
        check = repository.create_check_run(
            name=self.CHECK_NAME,
            head_sha=binding.commit_sha,
            external_id=str(binding.request_id),
            status="queued",
        )

        return FoundryCheckRun(check_run_id=check.id, binding=binding)