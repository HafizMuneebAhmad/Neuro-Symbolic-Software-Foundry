import asyncio

from mcp.shared.memory import create_connected_server_and_client_session

from foundry.mcp.server import create_server
from foundry.mcp.tool_access import ToolAccessPolicy


def test_mcp_authorizes_before_running_tool():
    token = "test-only-token-" * 3
    policy = ToolAccessPolicy(token=token, allowed_tools=frozenset({"allowed"}))
    calls = []

    def register_tools(server):
        @server.tool()
        def allowed() -> str:
            calls.append("allowed")
            return "ok"

        @server.tool()
        def restricted() -> str:
            calls.append("restricted")
            return "restricted"

    server = create_server(register_tools, access_policy=policy)

    async def run():
        async with create_connected_server_and_client_session(server) as session:
            missing = await session.call_tool("allowed", {})
            wrong = await session.call_tool(
                "allowed", {}, meta={"foundry/token": "wrong"}
            )
            denied = await session.call_tool(
                "restricted", {}, meta={"foundry/token": token}
            )

            assert missing.isError and wrong.isError and denied.isError
            assert calls == []

            accepted = await session.call_tool(
                "allowed", {}, meta={"foundry/token": token}
            )
            assert not accepted.isError
            assert calls == ["allowed"]

    asyncio.run(run())