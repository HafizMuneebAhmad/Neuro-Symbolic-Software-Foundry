from unittest.mock import patch

import pytest

from foundry.mcp.git_tools import GitRepositoryTools
from foundry.mcp.guardrails import workspace_file


@pytest.mark.parametrize(
    "path",
    [
        "../outside.txt",
        r"nested\..\outside.txt",
        r"C:relative.txt",
        r"\\server\share\file.txt",
        "report.txt:stream",
    ],
)
def test_rejects_unsafe_paths_for_read_and_write(tmp_path, path):
    for for_write in (False, True):
        with pytest.raises(ValueError, match="workspace-relative"):
            workspace_file(tmp_path, path, for_write=for_write)


def test_write_rejects_git_metadata(tmp_path):
    hooks = tmp_path / ".git" / "hooks"
    hooks.mkdir(parents=True)

    with pytest.raises(ValueError, match="Git metadata"):
        workspace_file(tmp_path, ".git/hooks/pre-commit", for_write=True)


@pytest.mark.parametrize(
    "args",
    [
        ("status",),
        ("ls-files", "--cached", "-z", "--others"),
    ],
)
def test_unapproved_git_arguments_never_reach_subprocess(tmp_path, args):
    tools = GitRepositoryTools(tmp_path)

    with patch("foundry.mcp.git_tools.subprocess.run") as run:
        with pytest.raises(ValueError, match="Unsupported Git"):
            tools._git(*args)

    run.assert_not_called()