import asyncio
from pathlib import Path

import pytest

from foundry.mcp.filesystem import MAX_READ_BYTES, WorkspaceFileReader
from foundry.mcp.schemas import ReadFileInput
from foundry.mcp.server import create_server


def test_registered_tool_reads_utf8_and_counts_bytes(tmp_path):
    data = "café\r\n".encode("utf-8")
    (tmp_path / "notes.txt").write_bytes(data)
    server = create_server(workspace_root=tmp_path)

    async def invoke():
        tools = await server.list_tools()
        assert "read_file" in {tool.name for tool in tools}
        return await server.call_tool("read_file", {"path": "notes.txt"})

    _, output = asyncio.run(invoke())

    assert output == {
        "path": "notes.txt",
        "content": "café\r\n",
        "byte_count": len(data),
    }


def test_rejects_parent_traversal(tmp_path):
    root = tmp_path / "workspace"
    root.mkdir()
    (tmp_path / "private.txt").write_text("private", encoding="utf-8")

    reader = WorkspaceFileReader(root)
    with pytest.raises(ValueError, match="workspace-relative"):
        reader.read(ReadFileInput(path="../private.txt"))


def test_rejects_symlink_to_external_file(tmp_path):
    root = tmp_path / "workspace"
    root.mkdir()
    external = tmp_path / "private.txt"
    external.write_text("private", encoding="utf-8")

    link: Path = root / "alias.txt"
    try:
        link.symlink_to(external)
    except OSError as error:
        pytest.skip(f"Symlink creation unavailable: {error}")

    with pytest.raises(ValueError, match="outside the workspace"):
        WorkspaceFileReader(root).read(ReadFileInput(path="alias.txt"))


def test_rejects_oversized_file(tmp_path):
    (tmp_path / "large.txt").write_bytes(b"x" * (MAX_READ_BYTES + 1))

    with pytest.raises(ValueError, match="exceeds"):
        WorkspaceFileReader(tmp_path).read(ReadFileInput(path="large.txt"))