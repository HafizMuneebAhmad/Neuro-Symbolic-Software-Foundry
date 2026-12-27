import asyncio
import os
import subprocess
from pathlib import Path

from mcp.server.fastmcp import FastMCP

from foundry.mcp.schemas import GitHeadOutput, GitTrackedFilesOutput

from foundry.mcp.guardrails import validate_git_arguments


class GitRepositoryTools:
    def __init__(self, workspace_root: Path) -> None:
        self.root = workspace_root.resolve(strict=True)
        if not self.root.is_dir():
            raise NotADirectoryError(self.root)

    def _git(self, *args: str) -> subprocess.CompletedProcess[bytes]:
        validate_git_arguments(args)
        # Ignore inherited overrides such as GIT_DIR and GIT_INDEX_FILE.
        env = {
            key: value
            for key, value in os.environ.items()
            if not key.upper().startswith("GIT_")
        }
        env["GIT_OPTIONAL_LOCKS"] = "0"
        env["GIT_TERMINAL_PROMPT"] = "0"

        return subprocess.run(
            ["git", "-C", str(self.root), *args],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=10,
            check=False,
            env=env,
        )

    def _require_repository_root(self) -> None:
        result = self._git("rev-parse", "--show-toplevel")
        if result.returncode != 0:
            raise ValueError("Workspace must be a Git working-tree root.")

        root_text = os.fsdecode(result.stdout).removesuffix("\n")
        if os.name == "nt":
            root_text = root_text.removesuffix("\r")

        if Path(root_text).resolve(strict=True) != self.root:
            raise ValueError("Workspace must be the repository root.")

    def head(self) -> GitHeadOutput:
        self._require_repository_root()
        result = self._git("rev-parse", "--verify", "--quiet", "HEAD^{commit}")

        if result.returncode == 1:
            return GitHeadOutput(commit=None)
        if result.returncode != 0:
            raise RuntimeError("Git could not read HEAD.")

        return GitHeadOutput(commit=result.stdout.decode("ascii").strip())

    def tracked_files(self) -> GitTrackedFilesOutput:
        self._require_repository_root()
        result = self._git("ls-files", "--cached", "-z")
        if result.returncode != 0:
            raise RuntimeError("Git could not read the index.")

        # NUL separation preserves spaces, tabs and newlines in filenames.
        paths = dict.fromkeys(
            os.fsdecode(entry)
            for entry in result.stdout.split(b"\0")
            if entry
        )
        return GitTrackedFilesOutput(paths=list(paths))

    def register(self, server: FastMCP) -> None:
        @server.tool()
        async def git_head() -> GitHeadOutput:
            """Return the current commit ID, or null if HEAD has no commit."""
            return await asyncio.to_thread(self.head)

        @server.tool()
        async def git_tracked_files() -> GitTrackedFilesOutput:
            """List workspace-relative paths recorded in the Git index."""
            return await asyncio.to_thread(self.tracked_files)