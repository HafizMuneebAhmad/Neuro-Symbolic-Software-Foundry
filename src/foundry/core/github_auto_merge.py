from github import Github

from foundry.core.github_branch_protection import GitHubBranchProtection
from foundry.core.github_check_runs import FoundryCheckRun, GitHubCheckRunService
from foundry.core.github_commit_builder import GeneratedCommit
from foundry.core.github_config import GitHubConfig
from foundry.core.human_approval_gate import HumanApprovalGate
from foundry.core.sandbox_status_gate import SandboxStatusGate
from foundry.core.security_audit_status_gate import SecurityAuditStatusGate
from foundry.schemas.github_run import BoundWorkflowRun


class AutoMergeBlocked(ValueError):
    pass


class ApprovedAutoMerge:
    def __init__(self, client: Github, config: GitHubConfig) -> None:
        self.client = client
        self.config = config

    def merge(
        self,
        run: BoundWorkflowRun,
        check: FoundryCheckRun,
        generated: GeneratedCommit,
    ) -> str:
        target = self.config.repository
        binding = run.binding

        if not target.allow_auto_merge:
            raise AutoMergeBlocked("Auto-merge is disabled.")

        if binding.event_name != "pull_request" or binding.pull_request_number is None:
            raise AutoMergeBlocked("Auto-merge requires a bound pull request.")

        if (
            binding.base_branch != target.base_branch
            or generated.repository_id != binding.repository_id
            or generated.parent_sha != binding.commit_sha
            or generated.commit_sha != binding.commit_sha
            or generated.created
        ):
            raise AutoMergeBlocked("Generated output is outside the approved PR head.")

        HumanApprovalGate.require_pass(run, check)
        SandboxStatusGate.require_pass(run, check)
        SecurityAuditStatusGate.require_pass(run, check)  

        protection = GitHubBranchProtection(self.client, self.config.app)
        protection.require_governance_check(binding)

        repo = self.client.get_repo(binding.repository_id)
        expected_name = f"{target.owner}/{target.name}"
        if repo.full_name.casefold() != expected_name.casefold():
            raise AutoMergeBlocked("Repository no longer matches configuration.")

        pr = repo.get_pull(binding.pull_request_number)
        if (
            pr.state != "open"
            or pr.draft is not False
            or pr.base.ref != binding.base_branch
            or pr.head.sha != binding.commit_sha
        ):
            raise AutoMergeBlocked("PR is closed, draft, retargeted, or stale.")

        remote = repo.get_check_run(check.check_run_id)
        app_id = (remote.raw_data.get("app") or {}).get("id")
        if (
            app_id != self.config.app.app_id
            or remote.name != GitHubCheckRunService.CHECK_NAME
            or remote.head_sha != binding.commit_sha
            or remote.external_id != str(binding.request_id)
        ):
            raise AutoMergeBlocked("GitHub check does not match the approved run.")

        if remote.status == "completed":
            if remote.conclusion != "success":
                raise AutoMergeBlocked("Existing governance check did not succeed.")
        else:
            remote.edit(status="completed", conclusion="success")

        result = pr.merge(sha=binding.commit_sha, merge_method="merge")
        if not result.merged or not result.sha:
            raise AutoMergeBlocked(f"GitHub declined the merge: {result.message}")

        return result.sha