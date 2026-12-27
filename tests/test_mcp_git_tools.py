import asyncio
import subprocess

import pytest

from foundry.mcp.git_tools import GitRepositoryTools
from foundry.mcp.server import create_server


def git(root, *args):
    return subprocess.run(
        ["git", "-C", str(root), *args],
        capture_output=True,
        text=True,
        check=True,
        timeout=10,
    ).stdout.strip()


def test_git_tools_through_mcp(tmp_path):
    git(tmp_path, "init")
    (tmp_path / "notes draft.txt").write_bytes(b"tracked\n")
    (tmp_path / "scratch.txt").write_bytes(b"untracked\n")
    git(tmp_path, "add", "--", "notes draft.txt")

    server = create_server(workspace_root=tmp_path)

    async def query():
        _, head = await server.call_tool("git_head", {})
        _, files = await server.call_tool("git_tracked_files", {})
        return head, files

    head, files = asyncio.run(query())
    assert head == {"commit": None}
    assert files == {"paths": ["notes draft.txt"]}

    git(
        tmp_path,
        "-c", "user.name=Foundry Test",
        "-c", "user.email=foundry@example.test",
        "-c", "commit.gpgSign=false",
        "commit", "-m", "Initial commit",
    )
    assert GitRepositoryTools(tmp_path).head().commit == git(
        tmp_path, "rev-parse", "HEAD"
    )


def test_nested_workspace_cannot_list_parent_repository(tmp_path):
    git(tmp_path, "init")
    nested = tmp_path / "nested"
    nested.mkdir()

    with pytest.raises(ValueError, match="repository root"):
        GitRepositoryTools(nested).tracked_files()