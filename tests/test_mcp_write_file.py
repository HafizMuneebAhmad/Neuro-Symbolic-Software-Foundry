import asyncio

import pytest

from foundry.mcp.file_writer import MAX_WRITE_BYTES, WorkspaceFileWriter
from foundry.mcp.schemas import WriteFileInput
from foundry.mcp.server import create_server


def test_write_tool_requires_opt_in_and_creates_utf8_file(tmp_path):
    async def run():
        reader = create_server(workspace_root=tmp_path)
        assert "write_file" not in {tool.name for tool in await reader.list_tools()}

        writer = create_server(workspace_root=tmp_path, allow_write=True)
        _, output = await writer.call_tool(
            "write_file",
            {"path": "notes.txt", "content": "café"},
        )
        return output

    assert asyncio.run(run()) == {"path": "notes.txt", "byte_count": 5}
    assert (tmp_path / "notes.txt").read_bytes() == "café".encode("utf-8")


def test_existing_file_survives_duplicate_write(tmp_path):
    target = tmp_path / "notes.txt"
    target.write_bytes(b"original")
    writer = WorkspaceFileWriter(tmp_path)

    with pytest.raises(FileExistsError):
        writer.write(WriteFileInput(path="notes.txt", content="replacement"))

    assert target.read_bytes() == b"original"
    assert list(tmp_path.iterdir()) == [target]


def test_write_rejects_parent_traversal(tmp_path):
    root = tmp_path / "workspace"
    root.mkdir()

    with pytest.raises(ValueError, match="workspace-relative"):
        WorkspaceFileWriter(root).write(
            WriteFileInput(path="../outside.txt", content="data")
        )

    assert not (tmp_path / "outside.txt").exists()


def test_limit_counts_encoded_bytes(tmp_path):
    content = "é" * (MAX_WRITE_BYTES // 2 + 1)

    with pytest.raises(ValueError, match="exceeds"):
        WorkspaceFileWriter(tmp_path).write(
            WriteFileInput(path="large.txt", content=content)
        )

    assert list(tmp_path.iterdir()) == []
    