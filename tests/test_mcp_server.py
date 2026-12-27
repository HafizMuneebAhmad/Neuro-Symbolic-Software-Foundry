import asyncio
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


def test_server_initializes_over_stdio():
    async def connect():
        src_dir = Path(__file__).resolve().parents[1] / "src"
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "foundry.mcp.server"],
            cwd=str(src_dir),
            env={"FOUNDRY_MCP_TOKEN": "handshake-test-only-" * 2},
        )

        async with stdio_client(params) as (reader, writer):
            async with ClientSession(reader, writer) as session:
                result = await session.initialize()
                assert result.serverInfo.name == "software-foundry"

    asyncio.run(asyncio.wait_for(connect(), timeout=15))