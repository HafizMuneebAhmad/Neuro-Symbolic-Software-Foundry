import asyncio

from github import Github

from foundry.core.github_event_parser import ParsedEvent
from foundry.core.github_target import ValidatedGitHubTarget
from foundry.graph.state import FoundryState
from foundry.graph.workflow_runner import FoundryWorkflowRunner
from foundry.schemas.github_events import IssueEvent, PullRequestEvent, PushEvent
from foundry.schemas.github_run import BoundWorkflowRun, GitHubRunBinding
from foundry.schemas.requirements import RequirementInput


class GitHubWorkflowDispatcher:
    def __init__(
        self,
        runner: FoundryWorkflowRunner,
        target: ValidatedGitHubTarget,
        *,
        installation_id: int,
        github_client: Github | None = None,
    ) -> None:
        self.runner = runner
        self.target = target
        self.installation_id = installation_id
        self.github_client = github_client

    async def dispatch(
        self,
        event: ParsedEvent,
        requirement: RequirementInput,
    ) -> FoundryState | None:
        run = await self.dispatch_bound(event, requirement)
        return run.state if run is not None else None

    async def dispatch_bound(
        self,
        event: ParsedEvent,
        requirement: RequirementInput,
    ) -> BoundWorkflowRun | None:
        if event.installation_id != self.installation_id:
            raise ValueError("GitHub installation does not match the configured app.")

        if (
            event.repository_id != self.target.repository_id
            or event.full_name.casefold() != self.target.full_name.casefold()
        ):
            raise ValueError("GitHub event does not match the validated repository.")

        if isinstance(event, PushEvent):
            if event.deleted or event.branch != self.target.branch:
                return None
            event_name = "push"
            sha = event.after

        elif isinstance(event, PullRequestEvent):
            if event.base_branch != self.target.branch:
                return None
            if event.action not in {"opened", "reopened", "synchronize"}:
                return None
            event_name = "pull_request"
            sha = event.head_sha

        elif isinstance(event, IssueEvent):
            if event.action not in {"opened", "reopened"}:
                return None
            event_name = "issues"
            sha = await asyncio.to_thread(self._issue_base_sha)

        else:
            raise TypeError("Unsupported parsed GitHub event.")

        if sha == "0" * 40:
            raise ValueError("A workflow run requires a nonzero commit SHA.")

        binding = GitHubRunBinding(
            request_id=requirement.request_id,
            installation_id=event.installation_id,
            repository_id=event.repository_id,
            base_branch=self.target.branch,
            commit_sha=sha,
            event_name=event_name,
            pull_request_number=event.number if isinstance(event, PullRequestEvent) else None,
        )

        state = await self.runner.run(requirement)
        completed_requirement = state.get("requirement")
        if (
            completed_requirement is None
            or completed_requirement.request_id != binding.request_id
        ):
            raise ValueError("Workflow result belongs to a different request.")

        return BoundWorkflowRun(binding=binding, state=state)

    def _issue_base_sha(self) -> str:
        if self.github_client is None:
            raise RuntimeError("Issue dispatch requires an authenticated GitHub client.")

        repository = self.github_client.get_repo(self.target.repository_id)
        branch = repository.get_branch(self.target.branch)

        if branch.name != self.target.branch:
            raise ValueError("GitHub resolved a different base branch.")

        return branch.commit.sha