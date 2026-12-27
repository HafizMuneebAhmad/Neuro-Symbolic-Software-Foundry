import asyncio
from typing import TYPE_CHECKING
from uuid import UUID

from mcp.server.fastmcp import FastMCP

from foundry.mcp.schemas import MCPToolOutput
from foundry.schemas.sandbox_execution import (
    SandboxExecutionReport,
    SandboxExecutionRequest,
    SandboxReportStatus,
)

if TYPE_CHECKING:
    from foundry.sandbox.execution_service import SandboxExecutionService


class SandboxToolOutput(MCPToolOutput):
    status: SandboxReportStatus
    report: SandboxExecutionReport


class SandboxTool:
    def __init__(
        self,
        service: "SandboxExecutionService",
        snapshot: SandboxExecutionRequest,
    ) -> None:
        self.service = service
        self._snapshot = snapshot.model_copy(deep=True)

    def register(self, server: FastMCP) -> None:
        @server.tool()
        async def run_sandbox(task_id: UUID) -> SandboxToolOutput:
            """Run compile, Ruff, mypy and pytest on the configured task snapshot."""
            if task_id != self._snapshot.task_id:
                raise ValueError("No sandbox snapshot configured for this task.")

            report = await asyncio.to_thread(
                self.service.run,
                self._snapshot.model_copy(deep=True),
                expected_task_id=self._snapshot.task_id,
                expected_artifacts=self._snapshot.artifacts,
            )
            return SandboxToolOutput(status=report.status, report=report)