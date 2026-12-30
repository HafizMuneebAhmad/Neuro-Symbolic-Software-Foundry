from github import Github, GithubException
from github.Repository import Repository

from foundry.schemas.github_run import GitHubRunBinding


class RollbackBlocked(ValueError):
    pass


class GitHubRollbackService:
    def __init__(self, client: Github, *, environment: str) -> None:
        if not environment.strip():
            raise ValueError("Deployment environment is required.")
        self.client = client
        self.environment = environment

    def handle(
        self,
        binding: GitHubRunBinding,
        *,
        deployment_id: int,
        merge_sha: str,
    ) -> int | None:
        if binding.event_name != "pull_request" or binding.pull_request_number is None:
            raise RollbackBlocked("Rollback requires a bound pull request.")

        repo = self.client.get_repo(binding.repository_id)
        deployment = repo.get_deployment(deployment_id)

        if deployment.environment != self.environment or deployment.sha != merge_sha:
            raise RollbackBlocked("Deployment environment or merge SHA mismatch.")

        latest = next(iter(repo.get_deployments(environment=self.environment)), None)
        if latest is None or latest.id != deployment_id:
            return None

        status = next(iter(deployment.get_statuses()), None)
        if status is None or status.state not in {"failure", "error"}:
            return None

        original = repo.get_pull(binding.pull_request_number)
        if (
            not original.merged
            or original.base.ref != binding.base_branch
            or original.head.sha != binding.commit_sha
            or original.merge_commit_sha != merge_sha
        ):
            raise RollbackBlocked("Failed deployment does not match the approved PR.")

        branch = repo.get_branch(binding.base_branch)
        if branch.name != binding.base_branch or branch.commit.sha != merge_sha:
            raise RollbackBlocked("Base branch moved after the failed deployment.")

        merge = repo.get_git_commit(merge_sha)
        if len(merge.parents) != 2 or merge.parents[1].sha != binding.commit_sha:
            raise RollbackBlocked("Expected a merge commit for the approved PR head.")

        previous = repo.get_git_commit(merge.parents[0].sha)
        name = f"foundry/rollback-{deployment_id}"
        self._ensure_rollback_branch(repo, name, merge, previous.tree)

        lookup = {
            "state": "all",
            "head": f"{repo.owner.login}:{name}",
            "base": binding.base_branch,
        }
        existing = next(iter(repo.get_pulls(**lookup)), None)
        if existing is not None:
            return existing.number

        try:
            rollback = repo.create_pull(
                title=f"Roll back failed deployment {deployment_id}",
                body=(
                    f"Deployment `{deployment_id}` failed on `{merge_sha}`.\n\n"
                    f"Restores the tree from `{previous.sha}` before "
                    f"PR #{binding.pull_request_number}."
                ),
                head=name,
                base=binding.base_branch,
                draft=True,
            )
        except GithubException as error:
            if error.status != 422:
                raise
            existing = next(iter(repo.get_pulls(**lookup)), None)
            if existing is None:
                raise
            return existing.number

        return rollback.number

    @staticmethod
    def _ensure_rollback_branch(repo: Repository, name: str, merge, restore_tree) -> None:
        ref_name = f"heads/{name}"
        try:
            ref = repo.get_git_ref(ref_name)
        except GithubException as error:
            if error.status != 404:
                raise

            revert = repo.create_git_commit(
                message=f"Restore tree before merge {merge.sha}",
                tree=restore_tree,
                parents=[merge],
            )
            try:
                repo.create_git_ref(ref=f"refs/{ref_name}", sha=revert.sha)
                return
            except GithubException as conflict:
                if conflict.status != 422:
                    raise
                ref = repo.get_git_ref(ref_name)

        existing = repo.get_git_commit(ref.object.sha)
        if (
            [parent.sha for parent in existing.parents] != [merge.sha]
            or existing.tree.sha != restore_tree.sha
        ):
            raise RollbackBlocked("Existing rollback branch has different content.")