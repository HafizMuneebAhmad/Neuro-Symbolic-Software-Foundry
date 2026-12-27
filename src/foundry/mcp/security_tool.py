import asyncio
from typing import Annotated

from mcp.server.fastmcp import FastMCP
from pydantic import Field

from foundry.agents.security_scanning_engine import SecurityScanningEngine
from foundry.mcp.schemas import MCPToolOutput
from foundry.schemas.code_artifact import ModuleCodeArtifact
from foundry.schemas.security_finding import SecurityFinding


class SecurityScanOutput(MCPToolOutput):
    files_scanned: int = Field(ge=1)
    findings: list[SecurityFinding]


def register_security_tool(server: FastMCP) -> None:
    @server.tool()
    async def scan_security(
        artifacts: Annotated[list[ModuleCodeArtifact], Field(min_length=1)],
    ) -> SecurityScanOutput:
        """Statically scan Python artifacts using the Foundry security rules."""
        engine = SecurityScanningEngine()
        files_scanned, findings = await asyncio.to_thread(engine.scan, artifacts)

        return SecurityScanOutput(
            files_scanned=files_scanned,
            findings=findings,
        )