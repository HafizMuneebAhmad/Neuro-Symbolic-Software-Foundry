import asyncio
import sys
from pathlib import Path

from mcp import StdioServerParameters

from foundry.mcp.client import FoundryMCPClient
from foundry.agents.registry import AgentRegistry
from foundry.core.orchestrator import FoundryOrchestrator


def test_stdio_client_discovers_reads_and_handles_denied_write(tmp_path):
    token = "client-integration-test-token-" * 2
    (tmp_path / "notes.txt").write_bytes("café".encode("utf-8"))

    server = StdioServerParameters(
        command=sys.executable,
        args=["-m", "foundry.mcp.server"],
        cwd=str(Path(__file__).resolve().parents[1] / "src"),
        env={
            "FOUNDRY_WORKSPACE_ROOT": str(tmp_path),
            "FOUNDRY_MCP_TOKEN": token,
            "FOUNDRY_ALLOW_WRITE": "1",
            "FOUNDRY_MCP_ALLOWED_TOOLS": "read_file",
        },
    )

    async def run():
        async with FoundryMCPClient.connect(server, token=token) as client:
            orchestrator = FoundryOrchestrator(
                AgentRegistry(),
                mcp_client=client,
            )

            names = {tool.name for tool in await client.list_tools()}
            assert {"read_file", "write_file"} <= names

            denied = await orchestrator.call_tool(
                "write_file",
                {"path": "blocked.txt", "content": "blocked"},
            )
            assert denied.isError
            assert not (tmp_path / "blocked.txt").exists()

            result = await orchestrator.call_tool(
                "read_file",
                {"path": "notes.txt"},
            )
            assert not result.isError
            assert result.structuredContent == {
                "path": "notes.txt",
                "content": "café",
                "byte_count": 5,
            }

    asyncio.run(asyncio.wait_for(run(), timeout=30))