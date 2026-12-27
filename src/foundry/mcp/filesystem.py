import os
import asyncio
from pathlib import Path, PureWindowsPath

from mcp.server.fastmcp import FastMCP

from foundry.mcp.schemas import ReadFileInput, ReadFileOutput

from foundry.mcp.guardrails import workspace_file


MAX_READ_BYTES = 1_048_576


class WorkspaceFileReader:
    def __init__(self, workspace_root: Path) -> None:
        self.root = workspace_root.resolve(strict=True)
        if not self.root.is_dir():
            raise NotADirectoryError(self.root)

    def read(self, request: ReadFileInput) -> ReadFileOutput:
        target = workspace_file(self.root, request.path, for_write=False)
        if not target.is_file():
            raise ValueError("Expected a regular file.")

        with target.open("rb") as file:
            data = file.read(MAX_READ_BYTES + 1)

        if len(data) > MAX_READ_BYTES:
            raise ValueError(f"File exceeds {MAX_READ_BYTES} bytes.")

        return ReadFileOutput(
            path=target.relative_to(self.root).as_posix(),
            content=data.decode("utf-8"),
            byte_count=len(data),
        )

    def register(self, server: FastMCP) -> None:
        @server.tool()
        async def read_file(path: str) -> ReadFileOutput:
            """Read a UTF-8 text file using a workspace-relative path."""
            request = ReadFileInput(path=path)
            return await asyncio.to_thread(self.read, request)