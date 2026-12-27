import os
import asyncio
from pathlib import Path, PureWindowsPath
from tempfile import NamedTemporaryFile

from mcp.server.fastmcp import FastMCP

from foundry.mcp.schemas import WriteFileInput, WriteFileOutput

from foundry.mcp.guardrails import workspace_file


MAX_WRITE_BYTES = 1_048_576


class WorkspaceFileWriter:
    def __init__(self, workspace_root: Path) -> None:
        self.root = workspace_root.resolve(strict=True)
        if not self.root.is_dir():
            raise NotADirectoryError(self.root)

    def _destination(self, path: str) -> Path:
        target = workspace_file(self.root, path, for_write=True)
        if not target.parent.is_dir():
            raise NotADirectoryError(target.parent)
        return target

    def write(self, request: WriteFileInput) -> WriteFileOutput:
        target = self._destination(request.path)

        if len(request.content) > MAX_WRITE_BYTES:
            raise ValueError(f"Content exceeds {MAX_WRITE_BYTES} bytes.")

        data = request.content.encode("utf-8")
        if len(data) > MAX_WRITE_BYTES:
            raise ValueError(f"Content exceeds {MAX_WRITE_BYTES} bytes.")

        with NamedTemporaryFile(dir=target.parent, delete=False) as staged:
            temporary = Path(staged.name)
            try:
                staged.write(data)
                staged.close()
                # Publish complete content only if the destination is unused.
                os.link(temporary, target)
            finally:
                staged.close()
                temporary.unlink(missing_ok=True)

        return WriteFileOutput(
            path=target.relative_to(self.root).as_posix(),
            byte_count=len(data),
        )
        
    def register(self, server: FastMCP) -> None:
        @server.tool()
        async def write_file(path: str, content: str) -> WriteFileOutput:
            """Create a new UTF-8 file in an existing workspace folder."""
            request = WriteFileInput(path=path, content=content)
            return await asyncio.to_thread(self.write, request)