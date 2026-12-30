from dataclasses import dataclass
from pathlib import PurePosixPath

from github import Github, InputGitTreeElement
from github.GitTree import GitTree

from foundry.agents.code_artifact_collector import CodeArtifactCollector
from foundry.core.github_check_runs import FoundryCheckRun
from foundry.core.human_approval_gate import HumanApprovalGate
from foundry.core.sandbox_status_gate import SandboxStatusGate
from foundry.core.security_audit_status_gate import SecurityAuditStatusGate
from foundry.schemas.github_run import BoundWorkflowRun


@dataclass(frozen=True)
class GeneratedCommit:
    repository_id: int
    parent_sha: str
    commit_sha: str
    created: bool


class GitHubCommitBuilder:
    def __init__(self, client: Github) -> None:
        self.client = client

    @staticmethod
    def _build_patch(
        files: dict[str, str],
        base_tree: GitTree,
    ) -> list[InputGitTreeElement]:
        if base_tree.truncated:
            raise ValueError("Cannot build a patch from an incomplete Git tree.")

        entries = {entry.path: entry for entry in base_tree.tree}
        patch = []

        for path, content in files.items():
            for parent in PurePosixPath(path).parents:
                ancestor = entries.get(parent.as_posix())
                if ancestor is not None and ancestor.type != "tree":
                    raise ValueError(f"Parent path is not a directory: {parent}")

            existing = entries.get(path)
            mode = "100644"

            if existing is not None:
                if existing.type != "blob" or existing.mode not in {"100644", "100755"}:
                    raise ValueError(f"Expected a regular file at {path}")
                mode = existing.mode

            patch.append(
                InputGitTreeElement(path=path, mode=mode, type="blob", content=content)
            )

        return patch

    def build(self, run: BoundWorkflowRun, check: FoundryCheckRun) -> GeneratedCommit:
        HumanApprovalGate.require_pass(run, check)
        SandboxStatusGate.require_pass(run, check)
        SecurityAuditStatusGate.require_pass(run, check)  # Includes verification gate.

        files = CodeArtifactCollector.build(run.state)
        binding = run.binding
        repo = self.client.get_repo(binding.repository_id)
        parent = repo.get_git_commit(binding.commit_sha)
        base_tree = repo.get_git_tree(parent.tree.sha, recursive=True)

        patch = self._build_patch(files, base_tree)
        tree = repo.create_git_tree(patch, base_tree=parent.tree)

        if tree.sha == parent.tree.sha:
            return GeneratedCommit(repo.id, parent.sha, parent.sha, created=False)

        commit = repo.create_git_commit(
            message=f"Apply Foundry changes for request {binding.request_id}",
            tree=tree,
            parents=[parent],
        )
        return GeneratedCommit(repo.id, parent.sha, commit.sha, created=True)